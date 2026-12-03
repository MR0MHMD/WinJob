"""موتور اجرای مرحله‌به‌مرحله فرم‌های مکالمه‌ای در دایرکت با پشتیبانی از کش موقت، سیاست تکرار و مهلت زمانی."""

from __future__ import annotations

import re
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import timezone

from product.direct.common.matching import _normalize
from product.direct.common import boxapi
from product.direct.common.cache_store import (
    clear_form_draft,
    get_form_draft,
    set_form_draft,
)
from product.direct.constants import FORM_CANCEL_PAYLOAD
from product.direct.subscriptions.services import as_datetime
from .models import ConversationForm, FormSubmission


def build_cancel_button() -> list[dict[str, str]]:
    """دکمه خروج فوری از فرم (فقط در پیام مقدمه ابتدای فرم نمایش داده می‌شود)."""
    return [
        {
            "type": "postback",
            "title": "انصراف از فرم ❌",
            "payload": FORM_CANCEL_PAYLOAD,
        }
    ]


def _question(schema, index):
    """متن سؤال را همراه گزینه‌های احتمالی آماده می‌کند."""
    question = schema["questions"][index]
    options = question["options"]
    total = len(schema["questions"])
    header = f"سؤال {index + 1} از {total}:\n" if total > 1 else ""
    body = question["prompt"] + ("\n" + "\n".join(f"• {o}" for o in options) if options else "")
    return header + body


def _answer(question, text):
    """پاسخ را بر اساس نوع سؤال اعتبارسنجی و ارقام را یکسان می‌کند."""
    value = text.strip()
    digits = value.translate(
        str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    )
    kind = question["kind"]
    if kind == "number":
        if not re.fullmatch(r"-?[0-9]{1,18}", digits):
            raise ValidationError("لطفاً یک عدد صحیح (حداکثر ۱۸ رقم) وارد کنید.")
        return digits
    if kind == "phone":
        if not re.fullmatch(r"09[0-9]{9}", digits):
            raise ValidationError("شمارهٔ همراه را با ۰۹ و در ۱۱ رقم وارد کنید.")
        return digits
    if kind == "email":
        try:
            validate_email(value)
        except ValidationError:
            raise ValidationError("لطفاً یک نشانی ایمیل معتبر وارد کنید.")
    if kind == "choice":
        for option in question["options"]:
            if _normalize(option) == _normalize(value):
                return option
        raise ValidationError("لطفاً یکی از گزینه‌های نمایش‌داده‌شده را بنویسید.")
    return value


def _persist_completed_submission(
    *,
    form: ConversationForm,
    connection,
    sender_id: str,
    schema: dict,
    answers: list,
    active_obj: FormSubmission | None = None,
) -> FormSubmission:
    """
    پاسخ‌نامهٔ تکمیل‌شده را بر اساس سیاست تکرار (ثبت جدید یا ویرایش رکورد قبلی) در دیتابیس ثبت می‌کند.
    """
    now = timezone.now()
    policy = schema.get("duplicate_policy") or form.duplicate_policy

    if policy == ConversationForm.DuplicatePolicy.OVERWRITE:
        prev_completed = (
            FormSubmission.objects.filter(
                form=form,
                connection=connection,
                sender_id=sender_id,
                status=FormSubmission.Status.COMPLETED,
            )
            .exclude(pk=active_obj.pk if active_obj else None)
            .order_by("-completed_at", "-pk")
            .first()
        )
        if prev_completed:
            prev_completed.schema = schema
            prev_completed.answers = answers
            prev_completed.completed_at = now
            prev_completed.save(update_fields=["schema", "answers", "completed_at"])
            if active_obj and active_obj.pk != prev_completed.pk:
                active_obj.delete()
            return prev_completed

    if active_obj:
        active_obj.answers = answers
        active_obj.status = FormSubmission.Status.COMPLETED
        active_obj.completed_at = now
        active_obj.save()
        return active_obj

    return FormSubmission.objects.create(
        form=form,
        connection=connection,
        sender_id=sender_id,
        status=FormSubmission.Status.COMPLETED,
        schema=schema,
        answers=answers,
        completed_at=now,
    )


def continue_form(active: FormSubmission, text: str) -> dict:
    """پاسخ بعدی یا لغو را روی نسخهٔ دیتابیسی فرم اعمال می‌کند."""
    if _normalize(text) == _normalize(active.schema["cancel_keyword"]):
        active.status = FormSubmission.Status.CANCELLED
        active.save()
        return {
            "kind": "text",
            "text": "تکمیل فرم لغو شد. هر زمان خواستید می‌توانید دوباره شروع کنید.",
            "is_finished": True,
            "submission_id": active.pk,
        }

    index = len(active.answers)
    try:
        value = _answer(active.schema["questions"][index], text)
    except ValidationError as error:
        return {
            "kind": "text",
            "text": error.messages[0] + "\n\n" + _question(active.schema, index),
            "is_finished": False,
            "submission_id": active.pk,
        }

    active.answers.append(value)
    if len(active.answers) == len(active.schema["questions"]):
        saved = _persist_completed_submission(
            form=active.form,
            connection=active.connection,
            sender_id=active.sender_id,
            schema=active.schema,
            answers=list(active.answers),
            active_obj=active,
        )
        return {
            "kind": "text",
            "text": active.schema["completion_text"],
            "is_finished": True,
            "submission_id": saved.pk,
        }

    active.save()
    return {
        "kind": "text",
        "text": _question(active.schema, len(active.answers)),
        "is_finished": False,
        "submission_id": active.pk,
    }


def start_form(form: ConversationForm, connection, sender_id: str):
    """
    فرم را آغاز می‌کند:
    - سیاست BLOCK را پیش از شروع چک می‌کند.
    - اگر save_incomplete خاموش باشد، جلسهٔ فرم را در کش اشتراکی نگه می‌دارد (بدون رکورد در دیتابیس تا زمان تکمیل).
    - اگر save_incomplete روشن باشد، بلافاصله FormSubmission در دیتابیس می‌سازد.
    """
    if not form or form.connection_id != connection.pk or not form.is_active:
        return None
    questions = [
        {
            "id": q.pk,
            "prompt": q.prompt,
            "kind": q.kind,
            "options": [o.strip() for o in q.options.splitlines() if o.strip()] if q.kind == "choice" else [],
        }
        for q in form.questions.all().order_by("position", "pk")
    ]
    if not 1 <= len(questions) <= 20:
        return None

    # جلوگیری از ثبت مجدد در حالت BLOCK
    if form.duplicate_policy == ConversationForm.DuplicatePolicy.BLOCK:
        already_done = FormSubmission.objects.filter(
            form=form,
            connection=connection,
            sender_id=sender_id,
            status=FormSubmission.Status.COMPLETED,
        ).exists()
        if already_done:
            msg = (form.already_submitted_text or "شما قبلاً این فرم را تکمیل کرده‌اید.").strip()
            return {
                "kind": "text",
                "intro_text": msg,
                "first_question_text": "",
                "text": msg,
                "buttons": None,
                "submission_id": None,
                "blocked": True,
            }

    # بستن هر جلسهٔ فعال قبلی همین کاربر (چه در کش و چه در دیتابیس)
    clear_form_draft(connection.pk, sender_id)
    FormSubmission.objects.filter(
        connection=connection,
        sender_id=sender_id,
        status=FormSubmission.Status.ACTIVE,
    ).update(status=FormSubmission.Status.CANCELLED)

    cancel_kw = (form.cancel_keyword or "لغو").strip()
    timeout_minutes = int(form.session_timeout_minutes or 60)
    schema = {
        "questions": questions,
        "completion_text": form.completion_text,
        "cancel_keyword": cancel_kw,
        "duplicate_policy": form.duplicate_policy,
        "timeout_minutes": timeout_minutes,
    }

    submission_id = None
    if form.save_incomplete:
        submission = FormSubmission.objects.create(
            form=form,
            connection=connection,
            sender_id=sender_id,
            schema=schema,
        )
        submission_id = submission.pk
    else:
        set_form_draft(
            connection.pk,
            sender_id,
            {
                "form_id": form.pk,
                "schema": schema,
                "answers": [],
            },
            timeout=timeout_minutes * 60,
        )

    intro_text = (
        f"📋 شروع فرم «{form.name}»\n"
        f"لطفاً در پاسخ هر سؤال، فقط اطلاعات خواسته‌شده را دقیق ارسال کنید.\n"
        f"هر زمان نخواستید ادامه دهید، روی دکمه زیر بزنید یا کلمه «{cancel_kw}» را بفرستید."
    )
    q1_text = _question(schema, 0)
    return {
        "kind": "text",
        "intro_text": intro_text,
        "first_question_text": q1_text,
        "text": intro_text + "\n\n" + q1_text,
        "buttons": build_cancel_button(),
        "submission_id": submission_id,
    }


def cancel_active_form(*, connection, sender_id: str) -> bool:
    """با کلیک روی دکمه «انصراف از فرم»، فرم فعال کاربر (در کش یا دیتابیس) را فوراً لغو می‌کند."""
    cancelled = False

    if get_form_draft(connection.pk, sender_id) is not None:
        clear_form_draft(connection.pk, sender_id)
        cancelled = True

    active = (
        FormSubmission.objects.filter(
            connection=connection,
            sender_id=sender_id,
            status=FormSubmission.Status.ACTIVE,
        )
        .order_by("-created_at")
        .first()
    )
    if active:
        active.status = FormSubmission.Status.CANCELLED
        active.save(update_fields=["status"])
        cancelled = True

    if not cancelled:
        return False

    if connection.instagram_user_id:
        boxapi.send_message(
            account_id=connection.instagram_user_id,
            recipient_id=sender_id,
            message="تکمیل فرم لغو شد. هر زمان خواستید می‌توانید دوباره شروع کنید.",
        )
    return True


def _is_db_submission_expired(active: FormSubmission) -> bool:
    """بررسی می‌کند آیا مهلت تکمیل فرم دیتابیسی منقضی شده است یا خیر."""
    timeout_minutes = int((active.schema or {}).get("timeout_minutes") or active.form.session_timeout_minutes or 60)
    ref_time = active.updated_at or active.created_at
    if not ref_time:
        return False
    dt = as_datetime(ref_time)
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return timezone.now() - dt > timedelta(minutes=timeout_minutes)


def handle_active_form_reply(*, connection, sender_id: str, text: str) -> bool:
    """
    پاسخ کاربر به فرم فعال (ابتدا در کش موقت و سپس در دیتابیس) را پردازش می‌کند.
    """
    # ۱. بررسی فرم موقت در کش (حالت save_incomplete=False)
    draft = get_form_draft(connection.pk, sender_id)
    if isinstance(draft, dict) and draft.get("schema"):
        schema = draft["schema"]
        answers = list(draft.get("answers") or [])
        timeout_sec = int(schema.get("timeout_minutes") or 60) * 60

        if _normalize(text) == _normalize(schema.get("cancel_keyword") or "لغو"):
            clear_form_draft(connection.pk, sender_id)
            reply_msg = "تکمیل فرم لغو شد. هر زمان خواستید می‌توانید دوباره شروع کنید."
        else:
            index = len(answers)
            try:
                value = _answer(schema["questions"][index], text)
            except ValidationError as error:
                reply_msg = error.messages[0] + "\n\n" + _question(schema, index)
                set_form_draft(connection.pk, sender_id, draft, timeout=timeout_sec)
            else:
                answers.append(value)
                if len(answers) == len(schema["questions"]):
                    form_obj = ConversationForm.objects.filter(pk=draft.get("form_id")).first()
                    if form_obj:
                        _persist_completed_submission(
                            form=form_obj,
                            connection=connection,
                            sender_id=sender_id,
                            schema=schema,
                            answers=answers,
                        )
                    clear_form_draft(connection.pk, sender_id)
                    reply_msg = schema.get("completion_text") or "پاسخ‌های شما ثبت شد."
                else:
                    draft["answers"] = answers
                    set_form_draft(connection.pk, sender_id, draft, timeout=timeout_sec)
                    reply_msg = _question(schema, len(answers))

        if connection.instagram_user_id:
            boxapi.send_message(
                account_id=connection.instagram_user_id,
                recipient_id=sender_id,
                message=reply_msg,
                buttons=None,
            )
        return True

    # ۲. بررسی فرم دیتابیسی فعال (حالت save_incomplete=True)
    active = (
        FormSubmission.objects.select_related("form")
        .filter(
            connection=connection,
            sender_id=sender_id,
            status=FormSubmission.Status.ACTIVE,
        )
        .order_by("-created_at")
        .first()
    )
    if not active:
        return False

    if _is_db_submission_expired(active):
        active.status = FormSubmission.Status.CANCELLED
        active.save(update_fields=["status"])
        return False

    res = continue_form(active, text)
    if connection.instagram_user_id:
        boxapi.send_message(
            account_id=connection.instagram_user_id,
            recipient_id=sender_id,
            message=res["text"],
            buttons=None,
        )
    return True
