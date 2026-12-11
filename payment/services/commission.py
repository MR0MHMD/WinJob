"""
سرویس محاسبه تقسیم کمیسیون (کمپین، محتوا و تسهیم ۵ حالته + تمدید مادام‌العمر وین دایرکت)
"""

from dataclasses import dataclass, field
from typing import Literal, Optional

from payment import constants
from payment.constants import COMMISSION_SETTINGS
from payment.models import Invoice

CampaignType = Literal['publish_only', 'content_only', 'mixed', 'windirect']
SourceType = Literal['campaign', 'content_order']


@dataclass
class CommissionBreakdown:
    """نتیجه محاسبه تقسیم کمیسیون."""
    total_commission: int
    campaign_type: CampaignType
    advertiser_province_id: Optional[int]

    ceo_amount: int = 0
    developer_amount: int = 0
    publish_manager_amount: int = 0
    content_manager_amount: int = 0
    regional_manager_amount: int = 0
    partner_amount: int = 0
    marketer_amount: int = 0
    site_maintenance_amount: int = 0

    partner_user_id: Optional[int] = None
    marketer_user_id: Optional[int] = None
    scenario: str = ''
    api_cost: int = 0
    server_maintenance: int = 0
    net_profit: int = 0

    setting_snapshot: dict = field(default_factory=dict)

    @property
    def sum_of_shares(self) -> int:
        return (
            self.ceo_amount
            + self.developer_amount
            + self.publish_manager_amount
            + self.content_manager_amount
            + self.regional_manager_amount
            + self.partner_amount
            + self.marketer_amount
            + self.site_maintenance_amount
        )

    @property
    def is_balanced(self) -> bool:
        return self.sum_of_shares == self.total_commission

    def __str__(self):
        return (
            f"CommissionBreakdown("
            f"type={self.campaign_type}, "
            f"total={self.total_commission}, "
            f"ceo={self.ceo_amount}, "
            f"dev={self.developer_amount}, "
            f"partner={self.partner_amount}, "
            f"marketer={self.marketer_amount}, "
            f"site={self.site_maintenance_amount}"
            f")"
        )


class CommissionCalculationError(Exception):
    """خطا در محاسبه کمیسیون"""
    pass


def _get_invoice(source_id: int, source_type: SourceType) -> Invoice:
    if source_type == 'campaign':
        invoice = Invoice.objects.filter(
            campaign_id=source_id,
            type=Invoice.Type.CAMPAIGN,
        ).first()
    elif source_type == 'content_order':
        invoice = Invoice.objects.filter(
            content_order_id=source_id,
            type=Invoice.Type.CONTENT_ORDER,
        ).first()
    else:
        raise CommissionCalculationError(f"نوع منبع نامعتبر: {source_type}")

    if not invoice:
        raise CommissionCalculationError(f"فاکتوری برای {source_type} با ID={source_id} پیدا نشد")
    if not invoice.is_paid:
        raise CommissionCalculationError(f"فاکتور {invoice.invoice_number} هنوز پرداخت نشده است")
    return invoice


def _detect_campaign_type(source_id: int, source_type: SourceType) -> CampaignType:
    from campaigns.models import Campaign
    from content_team.models import ContentOrder

    if source_type == 'campaign':
        campaign = Campaign.objects.filter(pk=source_id).first()
        if not campaign:
            raise CommissionCalculationError(f"کمپین با ID={source_id} پیدا نشد")
        return 'mixed' if campaign.content_orders.exists() else 'publish_only'
    elif source_type == 'content_order':
        order = ContentOrder.objects.filter(pk=source_id).first()
        if not order:
            raise CommissionCalculationError(f"سفارش محتوا با ID={source_id} پیدا نشد")
        if order.campaign_id:
            raise CommissionCalculationError(
                f"سفارش {source_id} وابسته به کمپین است. لطفاً از source_type='campaign' استفاده کنید"
            )
        return 'content_only'
    else:
        raise CommissionCalculationError(f"نوع منبع نامعتبر: {source_type}")


def _get_advertiser_province_id(source_id: int, source_type: SourceType) -> Optional[int]:
    from campaigns.models import Campaign
    from content_team.models import ContentOrder

    if source_type == 'campaign':
        campaign = Campaign.objects.select_related('advertiser__user__province').filter(pk=source_id).first()
        if campaign and campaign.advertiser.user.province_id:
            return campaign.advertiser.user.province_id
    elif source_type == 'content_order':
        order = ContentOrder.objects.select_related(
            'campaign__advertiser__user__province',
            'standalone_user__province',
        ).filter(pk=source_id).first()
        if order:
            if order.is_standalone and order.standalone_user:
                return order.standalone_user.province_id
            elif order.campaign and order.campaign.advertiser.user.province_id:
                return order.campaign.advertiser.user.province_id
    return None


def calculate_commission_breakdown(source_id: int, source_type: SourceType) -> CommissionBreakdown:
    invoice = _get_invoice(source_id, source_type)
    total_commission = int(invoice.commission)
    if total_commission <= 0:
        raise CommissionCalculationError(
            f"مبلغ کمیسیون فاکتور {invoice.invoice_number} صفر یا منفی است ({total_commission})"
        )
    campaign_type = _detect_campaign_type(source_id, source_type)
    advertiser_province_id = _get_advertiser_province_id(source_id, source_type)
    return _calculate_shares(
        total_commission=total_commission,
        campaign_type=campaign_type,
        advertiser_province_id=advertiser_province_id,
    )


def _calculate_shares(
    total_commission: int,
    campaign_type: CampaignType,
    advertiser_province_id: Optional[int],
    settings: Optional[dict] = None,
) -> CommissionBreakdown:
    if settings is None:
        settings = COMMISSION_SETTINGS

    pool = settings['top_managers_pool']
    pool_for_top_managers = total_commission * pool / 100
    ceo_amount = int(pool_for_top_managers * settings['ceo_share_from_pool'] / 100)
    developer_amount = int(pool_for_top_managers * settings['developer_share_from_pool'] / 100)

    publish_manager_amount = 0
    content_manager_amount = 0
    if campaign_type == 'publish_only':
        publish_manager_amount = int(total_commission * settings['publish_manager_share'] / 100)
    elif campaign_type == 'content_only':
        content_manager_amount = int(total_commission * settings['content_manager_share'] / 100)
    elif campaign_type == 'mixed':
        publish_manager_amount = int(total_commission * settings['mixed_publish_manager_share'] / 100)
        content_manager_amount = int(total_commission * settings['mixed_content_manager_share'] / 100)

    regional_manager_amount = 0
    if advertiser_province_id:
        regional_manager_amount = int(total_commission * settings['regional_manager_share'] / 100)

    allocated = (
        ceo_amount
        + developer_amount
        + publish_manager_amount
        + content_manager_amount
        + regional_manager_amount
    )
    site_maintenance_amount = total_commission - allocated

    breakdown = CommissionBreakdown(
        total_commission=total_commission,
        campaign_type=campaign_type,
        advertiser_province_id=advertiser_province_id,
        ceo_amount=ceo_amount,
        developer_amount=developer_amount,
        publish_manager_amount=publish_manager_amount,
        content_manager_amount=content_manager_amount,
        regional_manager_amount=regional_manager_amount,
        site_maintenance_amount=site_maintenance_amount,
        setting_snapshot=settings.copy(),
    )
    if not breakdown.is_balanced:
        raise CommissionCalculationError(
            f"خطا در محاسبه: جمع سهم‌ها ({breakdown.sum_of_shares}) با کل کمیسیون ({total_commission}) برابر نیست"
        )
    return breakdown


def calculate_subscription_breakdown(invoice: Invoice) -> CommissionBreakdown:
    """
    تسهیم درآمد ۵ حالته + تمدید مادام‌العمر وین دایرکت (مالیات ۱۰٪ خارج از تسهیم است):
    - هزینه نگهداری = هزینه دقیق API + ۵٪ از سود پس از کسر هزینه API
    - سود خالص = مبلغ خالص فاکتور - هزینه نگهداری
    ۱) مستقیم (بدون کد معرف): ۵۰٪ مدیرعامل / ۵۰٪ توسعه‌دهنده
    ۲) کد مشتری مستقیم: ۵۰٪ مدیرعامل / ۵۰٪ توسعه‌دهنده
    ۳) کد شریک تجاری: ۵۰٪ شریک تجاری / ۲۵٪ مدیرعامل / ۲۵٪ توسعه‌دهنده
    ۴) کد بازاریاب زیرمجموعه: ۳۰٪ بازاریاب / ۲۰٪ شریک تجاری / ۲۵٪ مدیرعامل / ۲۵٪ توسعه‌دهنده
    ۵) کد مشتری جذب‌شده توسط شبکه (۱ نسل): ۲۰٪ شریک تجاری / ۴۰٪ مدیرعامل / ۴۰٪ توسعه‌دهنده
    ۶) تمدید مادام‌العمر مشتری جذب‌شده: ۲۰٪ شریک تجاری / ۴۰٪ مدیرعامل / ۴۰٪ توسعه‌دهنده
    """
    from product.direct.subscriptions.models import ReferralCode, SubscriptionAccount

    if invoice.type != Invoice.Type.WINDIRECT or not invoice.is_paid:
        raise CommissionCalculationError('فاکتور اشتراک باید پرداخت شده باشد.')

    order = invoice.subscription_order
    quote = order.quote or {}
    total_net = int(invoice.plan_cost)

    # ۱) جداسازی هزینه نگهداری (هزینه API + ۵٪ از سود باقی‌مانده)
    raw_api_cost = int(quote.get('api_cost_estimate') or 0)
    api_cost = min(total_net, max(0, raw_api_cost))
    after_api = max(0, total_net - api_cost)
    server_pct = int(quote.get('server_maintenance_percent', constants.WINDIRECT_SERVER_MAINTENANCE_PERCENT))
    server_maintenance = after_api * server_pct // 100
    total_maintenance = api_cost + server_maintenance
    net_profit = total_net - total_maintenance

    buyer_account = SubscriptionAccount.objects.filter(user_id=order.user_id).first()
    buyer_partner_id = buyer_account.acquired_by_partner_id if buyer_account else None

    referral = None
    if order.referral_id:
        referral = ReferralCode.objects.select_related('owner', 'parent_partner').filter(pk=order.referral_id).first()

    scenario = 'organic'
    partner_user_id: Optional[int] = None
    marketer_user_id: Optional[int] = None
    partner_amount = 0
    marketer_amount = 0

    if referral is not None and referral.role == ReferralCode.Role.PARTNER:
        # سناریو ۳: کد معرف شریک تجاری (۵۰٪ شریک / ۲۵٪ مدیرعامل / ۲۵٪ توسعه‌دهنده)
        scenario = 'partner_direct'
        partner_user_id = referral.owner_id
        partner_amount = net_profit * 50 // 100

    elif (
        referral is not None
        and referral.role == ReferralCode.Role.MARKETER
        and referral.parent_partner_id
    ):
        # سناریو ۴: کد معرف بازاریاب زیرمجموعه (۳۰٪ بازاریاب / ۲۰٪ شریک / ۲۵٪ مدیرعامل / ۲۵٪ توسعه‌دهنده)
        scenario = 'marketer_sub'
        partner_user_id = referral.parent_partner_id
        marketer_user_id = referral.owner_id
        marketer_amount = net_profit * 30 // 100
        partner_amount = net_profit * 20 // 100

    elif referral is not None and referral.role == ReferralCode.Role.CUSTOMER:
        ref_owner_account = SubscriptionAccount.objects.filter(user_id=referral.owner_id).first()
        ref_owner_partner_id = ref_owner_account.acquired_by_partner_id if ref_owner_account else None
        if ref_owner_partner_id:
            # سناریو ۵: کد معرف مشتریِ جذب‌شده توسط شبکه بازاریابی (۱ نسل: ۲۰٪ شریک / ۴۰٪ / ۴۰٪)
            scenario = 'customer_from_network'
            partner_user_id = ref_owner_partner_id
            partner_amount = net_profit * 20 // 100
        elif buyer_partner_id:
            # تمدید مادام‌العمر خریداری که قبلاً توسط شبکه جذب شده (۲۰٪ شریک / ۴۰٪ / ۴۰٪)
            scenario = 'lifetime_renewal'
            partner_user_id = buyer_partner_id
            partner_amount = net_profit * 20 // 100
        else:
            # سناریو ۲: کد مشتری مستقیم ارگانیک (۵۰٪ / ۵۰٪)
            scenario = 'customer_organic'
    else:
        if buyer_partner_id:
            # تمدید مادام‌العمر بدون کد جدید (۲۰٪ شریک / ۴۰٪ / ۴۰٪)
            scenario = 'lifetime_renewal'
            partner_user_id = buyer_partner_id
            partner_amount = net_profit * 20 // 100
        else:
            # سناریو ۱: بدون کد معرف (۵۰٪ / ۵۰٪)
            scenario = 'organic'

    winjob_pool = net_profit - partner_amount - marketer_amount
    ceo_amount = winjob_pool // 2
    developer_amount = winjob_pool - ceo_amount

    return CommissionBreakdown(
        total_commission=total_net,
        campaign_type='windirect',
        advertiser_province_id=None,
        ceo_amount=ceo_amount,
        developer_amount=developer_amount,
        partner_amount=partner_amount,
        marketer_amount=marketer_amount,
        site_maintenance_amount=total_maintenance,
        partner_user_id=partner_user_id,
        marketer_user_id=marketer_user_id,
        scenario=scenario,
        api_cost=api_cost,
        server_maintenance=server_maintenance,
        net_profit=net_profit,
        setting_snapshot={
            'source': 'windirect_v2',
            'scenario': scenario,
            'net': total_net,
            'excluded_vat': invoice.plan_vat,
            'api_cost': api_cost,
            'server_maintenance': server_maintenance,
            'server_maintenance_percent': server_pct,
            'net_profit': net_profit,
            'partner_user_id': partner_user_id,
            'partner_amount': partner_amount,
            'marketer_user_id': marketer_user_id,
            'marketer_amount': marketer_amount,
            'ceo_amount': ceo_amount,
            'developer_amount': developer_amount,
            'rounding': 'remainder_to_developer',
        },
    )


def calculate_forward_subscription_breakdown(invoice: Invoice) -> CommissionBreakdown:
    """
    تسهیم درآمد ۵ حالته + تمدید مادام‌العمر وین فوروارد (مالیات خارج از تسهیم است):
    - هزینه نگهداری سیستم: دقیقاً ۱۰٪ از مبلغ خالص فاکتور (بدون کسر هزینه API)
    - سود خالص قابل تقسیم: ۹۰٪ باقی‌مانده
    ۱) مستقیم (بدون کد معرف): ۵۰٪ مدیرعامل / ۵۰٪ توسعه‌دهنده
    ۲) کد مشتری مستقیم: ۵۰٪ مدیرعامل / ۵۰٪ توسعه‌دهنده
    ۳) کد شریک تجاری: ۵۰٪ شریک تجاری / ۲۵٪ مدیرعامل / ۲۵٪ توسعه‌دهنده
    ۴) کد بازاریاب زیرمجموعه: ۳۰٪ بازاریاب / ۲۰٪ شریک تجاری / ۲۵٪ مدیرعامل / ۲۵٪ توسعه‌دهنده
    ۵) کد مشتری جذب‌شده توسط شبکه (۱ نسل): ۲۰٪ شریک تجاری / ۴۰٪ مدیرعامل / ۴۰٪ توسعه‌دهنده
    ۶) خریدهای بعدی مادام‌العمر مشتری جذب‌شده: ۲۰٪ شریک تجاری / ۴۰٪ مدیرعامل / ۴۰٪ توسعه‌دهنده
    """
    from product.forward.subscriptions.models import (
        ForwardReferralCode,
        ForwardSubscriptionAccount,
    )

    if invoice.type != Invoice.Type.WINFORWARD or not invoice.is_paid:
        raise CommissionCalculationError('فاکتور وین فوروارد باید پرداخت شده باشد.')

    order = invoice.forward_subscription_order
    if order is None:
        raise CommissionCalculationError('سفارش وین فوروارد متصل به فاکتور یافت نشد.')

    total_net = int(invoice.plan_cost or order.subtotal_amount or 0)
    if total_net <= 0:
        raise CommissionCalculationError('مبلغ خالص فاکتور وین فوروارد صفر یا نامعتبر است.')

    maint_pct = int(getattr(constants, 'WINFORWARD_SERVER_MAINTENANCE_PERCENT', 10))
    server_maintenance = total_net * maint_pct // 100
    net_profit = total_net - server_maintenance

    buyer_account = ForwardSubscriptionAccount.objects.filter(user_id=order.user_id).first()
    buyer_partner_id = buyer_account.acquired_by_partner_id if buyer_account else None

    referral = None
    if order.referral_id:
        referral = (
            ForwardReferralCode.objects.select_related('owner', 'parent_partner')
            .filter(pk=order.referral_id)
            .first()
        )

    scenario = 'organic'
    partner_user_id: Optional[int] = None
    marketer_user_id: Optional[int] = None
    partner_amount = 0
    marketer_amount = 0

    if referral is not None and referral.role == ForwardReferralCode.Role.PARTNER:
        scenario = 'partner_direct'
        partner_user_id = referral.owner_id
        partner_amount = net_profit * 50 // 100

    elif (
        referral is not None
        and referral.role == ForwardReferralCode.Role.MARKETER
        and referral.parent_partner_id
    ):
        scenario = 'marketer_sub'
        partner_user_id = referral.parent_partner_id
        marketer_user_id = referral.owner_id
        marketer_amount = net_profit * 30 // 100
        partner_amount = net_profit * 20 // 100

    elif referral is not None and referral.role == ForwardReferralCode.Role.CUSTOMER:
        ref_owner_account = ForwardSubscriptionAccount.objects.filter(user_id=referral.owner_id).first()
        ref_owner_partner_id = ref_owner_account.acquired_by_partner_id if ref_owner_account else None
        if ref_owner_partner_id:
            scenario = 'customer_from_network'
            partner_user_id = ref_owner_partner_id
            partner_amount = net_profit * 20 // 100
        elif buyer_partner_id:
            scenario = 'lifetime_renewal'
            partner_user_id = buyer_partner_id
            partner_amount = net_profit * 20 // 100
        else:
            scenario = 'customer_organic'
    else:
        if buyer_partner_id:
            scenario = 'lifetime_renewal'
            partner_user_id = buyer_partner_id
            partner_amount = net_profit * 20 // 100
        else:
            scenario = 'organic'

    winjob_pool = net_profit - partner_amount - marketer_amount
    ceo_amount = winjob_pool // 2
    developer_amount = winjob_pool - ceo_amount

    return CommissionBreakdown(
        total_commission=total_net,
        campaign_type='winforward',
        advertiser_province_id=None,
        ceo_amount=ceo_amount,
        developer_amount=developer_amount,
        partner_amount=partner_amount,
        marketer_amount=marketer_amount,
        site_maintenance_amount=server_maintenance,
        partner_user_id=partner_user_id,
        marketer_user_id=marketer_user_id,
        scenario=scenario,
        api_cost=0,
        server_maintenance=server_maintenance,
        net_profit=net_profit,
        setting_snapshot={
            'source': 'winforward_v1',
            'scenario': scenario,
            'net': total_net,
            'excluded_vat': int(invoice.plan_vat or 0),
            'api_cost': 0,
            'server_maintenance': server_maintenance,
            'server_maintenance_percent': maint_pct,
            'net_profit': net_profit,
            'partner_user_id': partner_user_id,
            'partner_amount': partner_amount,
            'marketer_user_id': marketer_user_id,
            'marketer_amount': marketer_amount,
            'ceo_amount': ceo_amount,
            'developer_amount': developer_amount,
            'rounding': 'remainder_to_developer',
        },
    )
