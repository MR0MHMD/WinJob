"""
سرویس واریز سهم کمیسیون به کیف پول کاربران (شامل مدیرعامل، توسعه‌دهنده، مدیران، شریک تجاری و بازاریاب وین دایرکت)
"""

from dataclasses import dataclass, field
from typing import Optional

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import CustomUser
from payment.models import Transaction, Wallet, Invoice, CommissionSplit
from payment.services.commission import (
    calculate_commission_breakdown,
    calculate_subscription_breakdown,
    calculate_forward_subscription_breakdown,
    CommissionCalculationError,
)


class PayoutError(Exception):
    """خطا در واریز کمیسیون"""
    pass


@dataclass
class PayoutResult:
    """نتیجه واریز"""
    success: bool = False
    message: str = ''
    transactions: list = field(default_factory=list)
    skipped_roles: list = field(default_factory=list)
    total_paid: int = 0
    site_maintenance_final: int = 0

    def add_transaction(self, tx: Transaction, role: str):
        self.transactions.append({
            'role': role,
            'transaction_id': tx.id,
            'user_id': tx.user_id,
            'amount': tx.amount,
        })
        self.total_paid += tx.amount

    def add_skipped(self, role: str, reason: str):
        self.skipped_roles.append({
            'role': role,
            'reason': reason,
        })

    def __str__(self):
        return (
            f"PayoutResult(success={self.success}, "
            f"transactions={len(self.transactions)}, "
            f"total_paid={self.total_paid})"
        )


def _find_user_by_role(role: str, province_id: Optional[int] = None) -> Optional[CustomUser]:
    queryset = CustomUser.objects.filter(role=role, is_active=True)
    if role == CustomUser.Role.REGIONAL_MANAGER:
        if not province_id:
            return None
        queryset = queryset.filter(province_id=province_id)
    users = list(queryset[:2])
    if len(users) > 1:
        raise PayoutError(f"بیش از یک کاربر با نقش {role} پیدا شد. لطفاً بررسی کنید.")
    return users[0] if users else None


def _require_user_by_role(role: str, role_label: str) -> CustomUser:
    user = _find_user_by_role(role)
    if not user:
        raise PayoutError(
            f"کاربری با نقش «{role_label}» پیدا نشد. لطفاً ابتدا این نقش را به یک کاربر اختصاص دهید."
        )
    return user


def _create_commission_transaction(
    user: CustomUser,
    amount: int,
    transaction_type: str,
    reference_id: str,
    description: str,
    campaign=None,
    invoice=None,
) -> Transaction:
    if amount <= 0:
        raise PayoutError(f"مبلغ واریز باید مثبت باشد (دریافت‌شده: {amount})")

    tx = Transaction.objects.create(
        user=user,
        amount=amount,
        type=transaction_type,
        status=Transaction.Status.SUCCESS,
        campaign=campaign,
        invoice=invoice,
        reference_id=reference_id,
        description=description,
    )
    wallet, _ = Wallet.objects.get_or_create(user=user)
    Wallet.objects.filter(pk=wallet.pk).update(balance=F('balance') + amount, updated_at=timezone.now())
    return tx


# noinspection PyTypeChecker
@transaction.atomic
def payout_commission(
    invoice: Invoice,
    campaign=None,
) -> PayoutResult:
    result = PayoutResult()

    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if campaign is not None and campaign.pk != invoice.campaign_id:
        raise PayoutError('کمپین ورودی با کمپین فاکتور مطابقت ندارد.')
    campaign = invoice.campaign if invoice.campaign_id else None

    if invoice.is_commission_paid:
        result.success = False
        result.message = f'کمیسیون فاکتور {invoice.invoice_number} قبلاً واریز شده است.'
        return result

    try:
        if invoice.type == Invoice.Type.WINDIRECT:
            breakdown = calculate_subscription_breakdown(invoice)
        elif invoice.type == Invoice.Type.WINFORWARD:
            breakdown = calculate_forward_subscription_breakdown(invoice)
        elif invoice.campaign_id:
            breakdown = calculate_commission_breakdown(source_id=invoice.campaign_id, source_type='campaign')
        elif invoice.content_order_id:
            breakdown = calculate_commission_breakdown(source_id=invoice.content_order_id, source_type='content_order')
        else:
            raise PayoutError(f'فاکتور {invoice.invoice_number} به هیچ کمپین یا سفارشی وصل نیست.')
    except CommissionCalculationError as e:
        raise PayoutError(f'خطا در محاسبه کمیسیون: {e}')

    reference_base = f"COMMISSION-{invoice.invoice_number}"
    site_maintenance_final = breakdown.site_maintenance_amount

    # مدیرعامل
    if breakdown.ceo_amount > 0:
        ceo_user = _require_user_by_role(CustomUser.Role.CEO, 'مدیرعامل')
        tx = _create_commission_transaction(
            user=ceo_user,
            amount=breakdown.ceo_amount,
            transaction_type=Transaction.Type.COMMISSION_CEO,
            reference_id=f"{reference_base}-ceo",
            description=_(f"سهم مدیرعامل از کمیسیون فاکتور {invoice.invoice_number}"),
            campaign=campaign,
            invoice=invoice,
        )
        result.add_transaction(tx, 'ceo')

    # توسعه‌دهنده
    if breakdown.developer_amount > 0:
        dev_user = _require_user_by_role(CustomUser.Role.DEVELOPER, 'توسعه‌دهنده')
        tx = _create_commission_transaction(
            user=dev_user,
            amount=breakdown.developer_amount,
            transaction_type=Transaction.Type.COMMISSION_DEVELOPER,
            reference_id=f"{reference_base}-developer",
            description=_(f"سهم توسعه‌دهنده از کمیسیون فاکتور {invoice.invoice_number}"),
            campaign=campaign,
            invoice=invoice,
        )
        result.add_transaction(tx, 'developer')

    # شریک تجاری (وین دایرکت / وین فوروارد)
    _is_wf = invoice.type == Invoice.Type.WINFORWARD
    _aff_prefix = "wf" if _is_wf else "wd"
    _aff_product_fa = "وین فوروارد" if _is_wf else "وین دایرکت"
    if breakdown.partner_amount > 0 and breakdown.partner_user_id:
        partner_user = CustomUser.objects.filter(pk=breakdown.partner_user_id, is_active=True).first()
        if partner_user:
            tx = _create_commission_transaction(
                user=partner_user,
                amount=breakdown.partner_amount,
                transaction_type=Transaction.Type.DEPOSIT,
                reference_id=f"{reference_base}-{_aff_prefix}-partner",
                description=_(f"پورسانت شریک تجاری {_aff_product_fa} — فاکتور {invoice.invoice_number}"),
                campaign=campaign,
                invoice=invoice,
            )
            result.add_transaction(tx, f'{_aff_prefix}_partner')
        else:
            site_maintenance_final += breakdown.partner_amount
            result.add_skipped(f'{_aff_prefix}_partner', 'کاربر شریک تجاری یافت نشد یا غیرفعال است')

    # بازاریاب زیرمجموعه (وین دایرکت / وین فوروارد)
    if breakdown.marketer_amount > 0 and breakdown.marketer_user_id:
        marketer_user = CustomUser.objects.filter(pk=breakdown.marketer_user_id, is_active=True).first()
        if marketer_user:
            tx = _create_commission_transaction(
                user=marketer_user,
                amount=breakdown.marketer_amount,
                transaction_type=Transaction.Type.DEPOSIT,
                reference_id=f"{reference_base}-{_aff_prefix}-marketer",
                description=_(f"پورسانت بازاریابی {_aff_product_fa} — فاکتور {invoice.invoice_number}"),
                campaign=campaign,
                invoice=invoice,
            )
            result.add_transaction(tx, f'{_aff_prefix}_marketer')
        else:
            site_maintenance_final += breakdown.marketer_amount
            result.add_skipped(f'{_aff_prefix}_marketer', 'کاربر بازاریاب یافت نشد یا غیرفعال است')

    # مدیر نشر
    if breakdown.publish_manager_amount > 0:
        is_instagram = campaign is not None and campaign.platform.slug.lower() == 'instagram'
        publish_role = (
            CustomUser.Role.HUMAN_MEDIA_MANAGER if is_instagram else CustomUser.Role.PUBLISH_MANAGER
        )
        publish_label = str(CustomUser.Role(publish_role).label)
        publish_user = _require_user_by_role(publish_role, publish_label)
        breakdown.setting_snapshot.update({
            'publishing_manager_role': publish_role,
            'publishing_manager_user_id': publish_user.pk,
            'campaign_platform_slug': campaign.platform.slug if campaign else None,
        })
        tx = _create_commission_transaction(
            user=publish_user,
            amount=breakdown.publish_manager_amount,
            transaction_type=(
                Transaction.Type.COMMISSION_HUMAN_MEDIA_MANAGER
                if is_instagram
                else Transaction.Type.COMMISSION_PUBLISH_MANAGER
            ),
            reference_id=f"{reference_base}-{publish_role}",
            description=_(f"سهم {publish_label} از کمیسیون فاکتور {invoice.invoice_number}"),
            campaign=campaign,
            invoice=invoice,
        )
        result.add_transaction(tx, publish_role)

    # مدیر محتوا
    if breakdown.content_manager_amount > 0:
        content_user = _require_user_by_role(CustomUser.Role.CONTENT_MANAGER, 'مدیر تولید محتوا')
        tx = _create_commission_transaction(
            user=content_user,
            amount=breakdown.content_manager_amount,
            transaction_type=Transaction.Type.COMMISSION_CONTENT_MANAGER,
            reference_id=f"{reference_base}-content",
            description=_(f"سهم مدیر محتوا از کمیسیون فاکتور {invoice.invoice_number}"),
            campaign=campaign,
            invoice=invoice,
        )
        result.add_transaction(tx, 'content_manager')

    # مدیر استانی
    if breakdown.regional_manager_amount > 0:
        regional_user = _find_user_by_role(
            CustomUser.Role.REGIONAL_MANAGER,
            province_id=breakdown.advertiser_province_id,
        )
        if regional_user:
            tx = _create_commission_transaction(
                user=regional_user,
                amount=breakdown.regional_manager_amount,
                transaction_type=Transaction.Type.COMMISSION_REGIONAL_MANAGER,
                reference_id=f"{reference_base}-regional",
                description=_(f"سهم مدیر استانی از کمیسیون فاکتور {invoice.invoice_number}"),
                campaign=campaign,
                invoice=invoice,
            )
            result.add_transaction(tx, 'regional_manager')
        else:
            site_maintenance_final += breakdown.regional_manager_amount
            result.add_skipped(
                'regional_manager',
                f'مدیر استانی برای استان {breakdown.advertiser_province_id} پیدا نشد — سهم به هزینه سایت اضافه شد',
            )

    result.site_maintenance_final = site_maintenance_final

    total_accounted = result.total_paid + site_maintenance_final
    if total_accounted != breakdown.total_commission:
        raise PayoutError(
            f"خطا در واریز: جمع واریز شده ({result.total_paid}) + هزینه سایت ({site_maintenance_final}) = "
            f"{total_accounted}، ولی کل کمیسیون {breakdown.total_commission} است."
        )

    CommissionSplit.objects.update_or_create(
        invoice=invoice,
        defaults={
            'ceo_amount': breakdown.ceo_amount,
            'developer_amount': breakdown.developer_amount,
            'publish_manager_amount': breakdown.publish_manager_amount,
            'content_manager_amount': breakdown.content_manager_amount,
            'regional_manager_amount': (
                0 if any(item['role'] == 'regional_manager' for item in result.skipped_roles)
                else breakdown.regional_manager_amount
            ),
            'site_maintenance_amount': site_maintenance_final,
            'snapshot': breakdown.setting_snapshot,
        },
    )

    if invoice.type == Invoice.Type.WINDIRECT and invoice.subscription_order_id:
        from product.direct.subscriptions.models import AffiliateCommission

        AffiliateCommission.objects.filter(order_id=invoice.subscription_order_id).update(paid_out=True)

    if invoice.type == Invoice.Type.WINFORWARD and invoice.forward_subscription_order_id:
        from product.forward.subscriptions.models import ForwardAffiliateCommission

        ForwardAffiliateCommission.objects.filter(order_id=invoice.forward_subscription_order_id).update(paid_out=True)

    invoice.commission_paid_at = timezone.now()
    invoice.save(update_fields=['commission_paid_at'])

    result.success = True
    result.message = (
        f'کمیسیون فاکتور {invoice.invoice_number} با موفقیت واریز شد. '
        f'(مجموع: {result.total_paid:,} تومان، هزینه سایت: {site_maintenance_final:,} تومان)'
    )
    return result
