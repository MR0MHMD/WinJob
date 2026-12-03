"""کوئری مشترک صفحهٔ پاسخ‌نامه‌ها و خروجی اکسل با پشتیبانی از فیلتر وضعیت و جستجو روی پاسخ‌ها."""

from __future__ import annotations

from django.shortcuts import get_object_or_404

from .models import ConversationForm, FormSubmission

_ARABIC_TO_PERSIAN = str.maketrans({"ي": "ی", "ك": "ک", "ة": "ه"})


def _norm_search(text: str) -> str:
    return (text or "").translate(_ARABIC_TO_PERSIAN).strip().lower()


def _submissions(request, pk):
    """فیلتر مشترک صفحهٔ پاسخ‌ها (جدول دیتابیسی) و خروجی اکسل را اعمال می‌کند."""
    form = get_object_or_404(ConversationForm, pk=pk, connection__owner=request.user)
    status = (request.GET.get("status") or "").strip()
    q = (request.GET.get("q") or "").strip()

    items = form.submissions.filter(connection__owner=request.user)
    if status in FormSubmission.Status.values:
        items = items.filter(status=status)
    else:
        status = ""

    if q:
        needle = _norm_search(q)
        matched_ids: list[int] = []
        for sub in items.only("id", "sender_id", "sender_username", "answers"):
            haystacks = [
                f"#{sub.pk}",
                str(sub.pk),
                sub.sender_id or "",
                sub.sender_username or "",
                *(str(ans) for ans in (sub.answers or []) if ans is not None),
            ]
            if any(needle in _norm_search(h) for h in haystacks):
                matched_ids.append(sub.pk)
        items = items.filter(pk__in=matched_ids)

    return form, items, status
