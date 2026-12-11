"""کلاینت یکپارچهٔ تعامل با API رسمی اینستاگرام و API سازمانی سقف پیج در BoxAPI."""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

import requests
from django.conf import settings

from product.direct.constants import (
    BOXAPI_DEFAULT_BASE_URL,
    BOXAPI_DEFAULT_TIMEOUT,
    BOXAPI_POSTS_DEFAULT_FIELDS,
    BOXAPI_POSTS_DEFAULT_LIMIT,
    BOXAPI_UPLOAD_TIMEOUT,
    BOXAPI_WALLET_DEFAULT_BASE_URL,
)

logger = logging.getLogger(__name__)


def _get_base_url() -> str:
    """آدرس پایهٔ BoxAPI را بدون اسلش انتهایی برمی‌گرداند."""
    return getattr(settings, "BOXAPI_BASE_URL", BOXAPI_DEFAULT_BASE_URL).rstrip("/")


def _get_api_key() -> str:
    """کلید احراز هویت X-Api-Key را از تنظیمات می‌خواند."""
    return getattr(settings, "BOXAPI_API_KEY", "").strip()


def _get_wallet_base_url() -> str:
    """آدرس پایهٔ API سازمانی کیف پول / سقف پیج BoxAPI را برمی‌گرداند."""
    return getattr(settings, "BOXAPI_WALLET_BASE_URL", BOXAPI_WALLET_DEFAULT_BASE_URL).rstrip("/")


def _get_wallet_token() -> str:
    """توکن Bearer بخش خرید اعتبار BoxAPI را از تنظیمات می‌خواند."""
    return getattr(settings, "BOXAPI_WALLET_TOKEN", "").strip()


def _auth_headers(*, json_content: bool = True) -> Optional[dict[str, str]]:
    api_key = _get_api_key()
    if not api_key:
        logger.error("BoxAPI API key is not configured.")
        return None
    headers = {"X-Api-Key": api_key}
    if json_content:
        headers["Content-Type"] = "application/json"
    return headers


def _request_json(
    method: str,
    path: str,
    *,
    payload: Optional[dict[str, Any]] = None,
    params: Optional[dict[str, Any]] = None,
    timeout: int = BOXAPI_DEFAULT_TIMEOUT,
) -> Optional[dict[str, Any]]:
    """درخواست JSON استاندارد به BoxAPI ارسال می‌کند و خروجی دیکشنری یا None برمی‌گرداند."""
    headers = _auth_headers(json_content=(payload is not None))
    if not headers:
        return None

    url = f"{_get_base_url()}{path}"
    try:
        response = requests.request(
            method,
            url,
            headers=headers,
            json=payload,
            params=params,
            timeout=timeout,
        )
        response.raise_for_status()
        return response.json()
    except requests.exceptions.HTTPError:
        logger.error(
            "BoxAPI HTTP error | %s %s | status=%s | body=%s",
            method,
            path,
            response.status_code,
            response.text[:400],
        )
        return None
    except requests.exceptions.RequestException as exc:
        logger.exception("BoxAPI network error | %s %s | error=%s", method, path, exc)
        return None
    except ValueError:
        logger.exception("BoxAPI invalid JSON response | %s %s", method, path)
        return None


def _post_action(action: str, payload: dict[str, Any]) -> Optional[dict[str, Any]]:
    """درخواست POST به اکشن‌های /service/actions/{action} ارسال می‌کند."""
    return _request_json("POST", f"/service/actions/{action}", payload=payload)


# ==================== اطلاعات سرویس و پیج‌های متصل ====================


def get_service_info() -> Optional[dict[str, Any]]:
    """اطلاعات سرویس، لینک اختصاصی OAuth، پلن و لیست پیج‌های متصل را می‌گیرد."""
    return _request_json("GET", "/service/info")


def get_accounts(page: int = 1) -> Optional[dict[str, Any]]:
    """لیست صفحه‌بندی‌شدهٔ پیج‌های متصل به BoxAPI را برمی‌گرداند."""
    return _request_json("GET", "/service/accounts", params={"page": page})


def set_account_active(account_id: str, is_active: bool) -> bool:
    """فعال‌سازی یا غیرفعال‌سازی موقت پیج متصل در سرور ابری (PUT /service/accounts/{id})."""
    if not account_id:
        return False
    result = _request_json(
        "PUT",
        f"/service/accounts/{account_id}",
        payload={"is_active": bool(is_active)},
    )
    return bool(result and result.get("success", True))


def delete_account(account_id: str) -> bool:
    """پیج متصل را از سرور ابری حذف می‌کند تا جایگاه آن آزاد شود (DELETE /service/accounts/{id})."""
    if not account_id:
        return False
    headers = _auth_headers(json_content=False)
    if not headers:
        return False

    url = f"{_get_base_url()}/service/accounts/{account_id}"
    try:
        response = requests.delete(url, headers=headers, timeout=BOXAPI_DEFAULT_TIMEOUT)
        if response.status_code == 404:
            # پیج از قبل در سرور ابری وجود نداشته است
            return True
        response.raise_for_status()
        try:
            result = response.json()
            return bool(result.get("success", True))
        except ValueError:
            return True
    except requests.exceptions.RequestException as exc:
        logger.exception("BoxAPI delete account failed | account_id=%s | error=%s", account_id, exc)
        return False


def get_profile(account_id: str) -> bool:
    """درخواست آسنکرون اطلاعات پروفایل پیج را ثبت می‌کند؛ نتیجه از طریق وبهوک می‌آید."""
    result = _post_action("get_profile", {"account_id": account_id})
    return bool(result and result.get("success"))


def get_logs(page: int = 1) -> Optional[dict[str, Any]]:
    """لاگ صفحه‌بندی‌شدهٔ درخواست‌ها و وبهوک‌های BoxAPI را دریافت می‌کند."""
    return _request_json("GET", "/service/actions/logs", params={"page": page})


# ==================== کامنت و پاسخ خصوصی ====================


def reply_to_comment(account_id: str, comment_id: str, message: str) -> bool:
    """پاسخ عمومی به یک کامنت ارسال می‌کند."""
    result = _post_action(
        "reply_comment",
        {
            "account_id": account_id,
            "comment_id": comment_id,
            "message": message,
        },
    )
    return bool(result and result.get("success"))


def send_private_reply(
    account_id: str,
    comment_id: str,
    message: str,
    buttons: Optional[list[dict[str, Any]]] = None,
    quick_replies: Optional[list[dict[str, Any]]] = None,
) -> bool:
    """
    پاسخ خصوصی (دایرکت اولیه) به صاحب کامنت ارسال می‌کند.
    محدودیت متا: حداکثر تا ۷ روز پس از ثبت کامنت و فقط یک بار برای هر کامنت.
    """
    payload: dict[str, Any] = {
        "account_id": account_id,
        "comment_id": comment_id,
        "message": message,
    }
    if buttons:
        payload["buttons"] = buttons
    if quick_replies:
        payload["quick_replies"] = quick_replies

    result = _post_action("private_reply", payload)
    return bool(result and result.get("success"))


# ==================== دایرکت، ویترین (Generic Template) و مدیا ====================


def send_message(
    account_id: str,
    recipient_id: str,
    message: str,
    buttons: Optional[list[dict[str, Any]]] = None,
    quick_replies: Optional[list[dict[str, Any]]] = None,
) -> bool:
    """پیام متنی دایرکت (با پشتیبانی اختیاری از buttons و quick_replies) ارسال می‌کند."""
    payload: dict[str, Any] = {
        "account_id": account_id,
        "recipient_id": recipient_id,
        "message": message,
    }
    if buttons:
        payload["buttons"] = buttons
    if quick_replies:
        payload["quick_replies"] = quick_replies

    result = _post_action("send_message", payload)
    return bool(result and result.get("success"))


def send_generic_template(
    account_id: str,
    recipient_id: str,
    elements: list[dict[str, Any]],
) -> bool:
    """پیام قالب‌دار کارتی (ویترین / Generic Template) در دایرکت ارسال می‌کند."""
    if not elements:
        return False
    result = _post_action(
        "send_generic_template",
        {
            "account_id": account_id,
            "recipient_id": recipient_id,
            "elements": elements,
        },
    )
    return bool(result and result.get("success"))


def send_attachment(
    account_id: str,
    recipient_id: str,
    attachment_type: str,
    url: str,
) -> bool:
    """فایل صوتی، ویدیو یا PDF را در دایرکت ارسال می‌کند."""
    result = _post_action(
        "send_attachment",
        {
            "account_id": account_id,
            "recipient_id": recipient_id,
            "attachment_type": attachment_type,
            "url": url,
        },
    )
    return bool(result and result.get("success"))


def send_image(
    account_id: str,
    recipient_id: str,
    images: list[dict[str, str]],
) -> bool:
    """یک تا ده تصویر را در دایرکت ارسال می‌کند."""
    result = _post_action(
        "send_image",
        {
            "account_id": account_id,
            "recipient_id": recipient_id,
            "images": images,
        },
    )
    return bool(result and result.get("success"))


# ==================== اکشن‌های آسنکرون (پست‌ها و بررسی فالو) ====================


def request_list_posts(
    account_id: str,
    fields: Optional[list[str]] = None,
    limit: int = BOXAPI_POSTS_DEFAULT_LIMIT,
) -> bool:
    """درخواست آسنکرون لیست پست‌های پیج را ثبت می‌کند؛ نتیجه از طریق وبهوک می‌آید."""
    payload = {
        "account_id": account_id,
        "fields": list(fields or BOXAPI_POSTS_DEFAULT_FIELDS),
        "limit": limit,
    }
    result = _post_action("list_posts", payload)
    return bool(result and result.get("success"))


def request_list_stories(
    account_id: str,
    limit: int = BOXAPI_POSTS_DEFAULT_LIMIT,
) -> bool:
    """درخواست آسنکرون لیست استوری‌های فعال پیج را ثبت می‌کند؛ نتیجه از طریق وبهوک می‌آید."""
    payload = {
        "account_id": account_id,
        "limit": limit,
    }
    result = _post_action("list_stories", payload)
    return bool(result and result.get("success"))


def get_follow_status(account_id: str, customer_id: str) -> bool:
    """درخواست آسنکرون بررسی وضعیت فالو را ثبت می‌کند؛ نتیجه از طریق وبهوک می‌آید."""
    result = _post_action(
        "follow_status",
        {
            "account_id": account_id,
            "customer_id": customer_id,
        },
    )
    return bool(result and result.get("success"))


# ==================== مدیریت فایل‌های آپلودشده در BoxAPI ====================


def upload_file(username: str, file_obj, file_type: Optional[str] = None) -> dict[str, Any]:
    """فایل را در فضای ابری BoxAPI آپلود می‌کند و لینک و شناسهٔ آن را برمی‌گرداند."""
    headers = _auth_headers(json_content=False)
    if not headers:
        return {"success": False, "url": None, "file_id": None, "raw": None}

    url = f"{_get_base_url()}/service/uploads"
    files = {
        "file": (
            getattr(file_obj, "name", "file"),
            file_obj,
            file_type or "application/octet-stream",
        ),
    }

    try:
        response = requests.post(
            url,
            headers=headers,
            files=files,
            data={"username": username},
            timeout=BOXAPI_UPLOAD_TIMEOUT,
        )
        response.raise_for_status()
        result = response.json()
    except requests.exceptions.HTTPError:
        logger.error(
            "BoxAPI upload HTTP error | status=%s | body=%s",
            response.status_code,
            response.text[:400],
        )
        return {"success": False, "url": None, "file_id": None, "raw": None}
    except requests.exceptions.RequestException as exc:
        logger.exception("BoxAPI upload network error | error=%s", exc)
        return {"success": False, "url": None, "file_id": None, "raw": None}
    except ValueError:
        logger.exception("BoxAPI upload invalid JSON response")
        return {"success": False, "url": None, "file_id": None, "raw": None}

    data_resp = result.get("data") or {}
    file_url = (
        data_resp.get("path")
        or data_resp.get("url")
        or data_resp.get("file_url")
        or result.get("url")
    )
    file_id = data_resp.get("id") or data_resp.get("file_id") or data_resp.get("uuid")

    if not result.get("success") or not file_url:
        logger.error("BoxAPI upload failed | file_id=%s | result=%s", file_id, result)
        return {"success": False, "url": None, "file_id": file_id, "raw": result}

    return {"success": True, "url": file_url, "file_id": file_id, "raw": result}


def list_files(page: int = 1) -> Optional[dict[str, Any]]:
    """لیست صفحه‌بندی‌شدهٔ فایل‌های آپلودشده در فضای ابری BoxAPI را برمی‌گرداند (GET /service/uploads)."""
    return _request_json("GET", "/service/uploads", params={"page": page})


def get_storage_usage(username: Optional[str] = None) -> Optional[dict[str, Any]]:
    """اطلاعات مصرف فضای ذخیره‌سازی ابری را برمی‌گرداند (GET /service/uploads/usage)."""
    params = {"username": username} if username else None
    return _request_json("GET", "/service/uploads/usage", params=params)


def delete_file(file_id: str) -> bool:
    """فایل آپلودشده را با شناسهٔ UUID از فضای ابری BoxAPI حذف می‌کند (DELETE /service/uploads/{id})."""
    if not file_id:
        return False

    headers = _auth_headers(json_content=False)
    if not headers:
        return False

    url = f"{_get_base_url()}/service/uploads/{file_id}"
    try:
        response = requests.delete(url, headers=headers, timeout=BOXAPI_DEFAULT_TIMEOUT)
        if response.status_code == 404:
            return True
        response.raise_for_status()
        result = response.json()
    except (requests.exceptions.RequestException, ValueError) as exc:
        logger.exception("BoxAPI delete file failed | file_id=%s | error=%s", file_id, exc)
        return False

    return bool(result.get("success"))


# ==================== API سازمانی سقف پیج (BoxAPI Wallet v1) ====================


def _wallet_request(
    method: str,
    path: str,
    *,
    payload: Optional[dict[str, Any]] = None,
    retries: int = 2,
) -> dict[str, Any]:
    """
    درخواست احراز هویت‌شده با Bearer Token به API سازمانی سقف پیج BoxAPI.
    در خطای همزمانی 409 (bpm_busy) به‌صورت خودکار retry می‌کند و هرگز توکن را در لاگ ثبت نمی‌کند.
    """
    token = _get_wallet_token()
    if not token:
        return {
            "ok": False,
            "status_code": 0,
            "code": "wallet_token_missing",
            "message": "تنظیم BOXAPI_WALLET_TOKEN مقداردهی نشده است.",
            "data": {},
        }

    headers = {"Authorization": f"Bearer {token}"}
    if payload is not None:
        headers["Content-Type"] = "application/json"

    url = f"{_get_wallet_base_url()}{path}"
    attempt = 0
    while True:
        attempt += 1
        try:
            response = requests.request(
                method,
                url,
                headers=headers,
                json=payload,
                timeout=BOXAPI_DEFAULT_TIMEOUT,
            )
            try:
                body = response.json()
            except ValueError:
                body = {}

            if response.status_code == 409 and attempt <= retries:
                logger.warning("BoxAPI wallet busy (409) on %s %s; retrying (%s/%s)", method, path, attempt, retries)
                time.sleep(1.2)
                continue

            if response.ok and body.get("success"):
                return {
                    "ok": True,
                    "status_code": response.status_code,
                    "code": "",
                    "message": "",
                    "data": body.get("data") or {},
                }

            err_code = str(body.get("code") or "")
            err_msg = str(body.get("message") or f"HTTP {response.status_code}")
            logger.error(
                "BoxAPI wallet error | %s %s | status=%s | code=%s | message=%s",
                method,
                path,
                response.status_code,
                err_code,
                err_msg[:300],
            )
            return {
                "ok": False,
                "status_code": response.status_code,
                "code": err_code,
                "message": err_msg,
                "data": body.get("data") or {},
            }
        except requests.exceptions.RequestException as exc:
            logger.exception("BoxAPI wallet network error | %s %s | error=%s", method, path, exc)
            return {
                "ok": False,
                "status_code": 0,
                "code": "network_error",
                "message": str(exc),
                "data": {},
            }


def get_page_limit() -> dict[str, Any]:
    """وضعیت لحظه‌ای سقف پیج، تعداد پیج‌های متصل، قیمت روزانه و موجودی کیف پول BoxAPI (بدون کش)."""
    return _wallet_request("GET", "/page-limit")


def change_page_limit(action: str, quantity: int) -> dict[str, Any]:
    """افزایش یا کاهش سقف پیج پلن سازمانی (action: increase | decrease, quantity: تعداد تغییر)."""
    if action not in ("increase", "decrease"):
        return {"ok": False, "status_code": 400, "code": "invalid_action", "message": "عملیات نامعتبر است.", "data": {}}
    qty = int(quantity)
    if qty < 1 or qty > 10000:
        return {"ok": False, "status_code": 400, "code": "bpm_invalid_qty", "message": "تعداد پیج نامعتبر است.", "data": {}}
    return _wallet_request("POST", "/page-limit", payload={"action": action, "quantity": qty})


def ensure_page_slot_available() -> dict[str, Any]:
    """
    معماری بافر روزانه: پیش از اتصال پیج جدید بررسی می‌کند آیا جایگاه خالی وجود دارد یا خیر.
    - اگر BOXAPI_WALLET_TOKEN تنظیم نشده یا مقیاس‌دهی خودکار خاموش باشد، بدون خطا عبور می‌کند.
    - اگر pages_used < page_limit باشد (جایگاه خالی از امروز موجود است)، بدون هزینه اضافه عبور می‌کند.
    - در غیر این صورت دقیقاً ۱ جایگاه به سقف پیج اضافه می‌کند.
    """
    if not getattr(settings, "BOXAPI_AUTO_SCALE_PAGE_LIMIT", True) or not _get_wallet_token():
        return {"ok": True, "skipped": True, "increased": False}

    status_res = get_page_limit()
    if not status_res.get("ok"):
        return status_res

    data = status_res.get("data") or {}
    page_limit = int(data.get("page_limit") or 0)
    pages_used = int(data.get("pages_used") or 0)

    if pages_used < page_limit:
        return {
            "ok": True,
            "skipped": False,
            "increased": False,
            "reclaimed": 0,
            "page_limit": page_limit,
            "pages_used": pages_used,
            "balance": int(data.get("balance") or 0),
        }

    # لایه ۱ (Just-In-Time Reclaim): پیش از پرداخت هزینه افزایش سقف، پیج‌های اشتراک منقضی‌شده را آزاد می‌کنیم
    reclaimed = 0
    try:
        from product.direct.connections.services import disconnect_expired_subscription_connections

        reclaim_res = disconnect_expired_subscription_connections(dry_run=False)
        reclaimed = int(reclaim_res.get("disconnected") or 0)
    except Exception:
        logger.exception("WinDirect JIT expired-page reclaim failed before page_limit increase")

    if reclaimed > 0:
        refreshed_res = get_page_limit()
        if refreshed_res.get("ok"):
            refreshed_data = refreshed_res.get("data") or {}
            page_limit = int(refreshed_data.get("page_limit") or page_limit)
            pages_used = int(refreshed_data.get("pages_used") or 0)
            if pages_used < page_limit:
                logger.info(
                    "WinDirect JIT reclaim freed %d expired slot(s); reused slot without increase (used=%d, limit=%d)",
                    reclaimed,
                    pages_used,
                    page_limit,
                )
                return {
                    "ok": True,
                    "skipped": False,
                    "increased": False,
                    "reclaimed": reclaimed,
                    "page_limit": page_limit,
                    "pages_used": pages_used,
                    "balance": int(refreshed_data.get("balance") or 0),
                }

    inc_res = change_page_limit("increase", 1)
    if inc_res.get("ok"):
        inc_data = inc_res.get("data") or {}
        return {
            "ok": True,
            "skipped": False,
            "increased": True,
            "page_limit": int(inc_data.get("page_limit") or (page_limit + 1)),
            "pages_used": pages_used,
            "charged": int(inc_data.get("charged") or 0),
            "new_balance": int(inc_data.get("new_balance") or 0),
        }
    return inc_res


def sync_page_limit_to_used(*, dry_run: bool = False) -> dict[str, Any]:
    """
    جمع‌بندی شبانه: سقف پیج را دقیقاً به تعداد پیج‌های متصل فعلی کاهش می‌دهد تا روز بعد هزینه جایگاه خالی کسر نشود.
    """
    status_res = get_page_limit()
    if not status_res.get("ok"):
        return status_res

    data = status_res.get("data") or {}
    page_limit = int(data.get("page_limit") or 0)
    pages_used = int(data.get("pages_used") or 0)
    daily_unit_price = int(data.get("daily_unit_price") or 0)
    balance = int(data.get("balance") or 0)
    excess = max(0, page_limit - pages_used)

    if excess == 0 or dry_run:
        return {
            "ok": True,
            "dry_run": dry_run,
            "previous_limit": page_limit,
            "pages_used": pages_used,
            "excess": excess,
            "decreased": 0,
            "new_limit": page_limit,
            "daily_unit_price": daily_unit_price,
            "balance": balance,
        }

    dec_res = change_page_limit("decrease", excess)
    if not dec_res.get("ok"):
        return dec_res

    dec_data = dec_res.get("data") or {}
    return {
        "ok": True,
        "dry_run": False,
        "previous_limit": page_limit,
        "pages_used": pages_used,
        "excess": excess,
        "decreased": excess,
        "new_limit": int(dec_data.get("page_limit", pages_used)),
        "daily_unit_price": daily_unit_price,
        "balance": int(dec_data.get("new_balance", balance)),
    }
