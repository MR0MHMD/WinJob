"""
تنظیمات ثابت کمیسیون، مالیات و نرخ‌گذاری پویای وین دایرکت
"""

from decimal import Decimal

# ==================== کمیسیون پلتفرم ====================
PLATFORM_COMMISSION = 0.15  # 15%


# ==================== مالیات بر ارزش افزوده ====================
VAT_PERCENT = 0.10  # 10%


# ==================== تسهیم کمیسیون کمپین و محتوا ====================
COMMISSION_SETTINGS = {
    'top_managers_pool': 60,
    'ceo_share_from_pool': 60,
    'developer_share_from_pool': 40,
    'publish_manager_share': 30,
    'content_manager_share': 30,
    'mixed_publish_manager_share': 15,
    'mixed_content_manager_share': 15,
    'regional_manager_share': 5,
}

# ==================== نرخ‌گذاری فالوورمحور وین دایرکت (نسخه ۲) ====================
WINDIRECT_FOLLOWER_PRO_THRESHOLD = 30000  # <= 30,000 اقتصادی | >= 30,001 حرفه‌ای
WINDIRECT_ECONOMY_MONTHLY_PRICE = 499000  # تومان — پیج اول اقتصادی
WINDIRECT_PRO_MONTHLY_PRICE = 1390000     # تومان — پیج اول حرفه‌ای
WINDIRECT_TIER_MULTIPLIERS = (
    Decimal("1.00"),  # پیج اول: ۱۰۰٪
    Decimal("0.80"),  # پیج دوم: ۸۰٪
    Decimal("0.65"),  # پیج سوم: ۶۵٪
    Decimal("0.50"),  # پیج چهارم به بعد: ۵۰٪
)
WINDIRECT_EXTRA_PAGE_RATIO = Decimal("0.50")  # نرخ پیج چهارم به بعد (سازگاری عقب‌رو)

WINDIRECT_DURATION_MONTHS = {
    30: 1,
    90: 3,
    365: 12,
}
WINDIRECT_DURATION_DISCOUNTS = {
    30: Decimal("0"),
    90: Decimal("0.07"),   # ۷٪ تخفیف سه‌ماهه
    365: Decimal("0.10"),  # ۱۰٪ تخفیف سالانه
}
WINDIRECT_MISMATCH_PENALTY = 20000  # جریمه زیرساخت عدم تطابق فالوور هنگام ارتقا (تومان)

# ==================== کد معرف و هدیه روز اشتراک ====================
WINDIRECT_BUYER_GIFT_DAYS = 3       # هر خریدار با کد معرف معتبر +۳ روز
WINDIRECT_REFERRER_GIFT_DAYS = 3    # صاحب کد مشتری عادی +۳ روز
WINDIRECT_REFERRAL_DISCOUNT_PERCENT = 0

# ==================== هزینه نگهداری و تسهیم ۵ حالته سود خالص وین دایرکت ====================
WINDIRECT_SERVER_MAINTENANCE_PERCENT = 5      # ۵٪ از سود پس از کسر هزینه API
WINDIRECT_DEFAULT_API_DAILY_COST = 5000       # نرخ پیش‌فرض روزانه هر پیج در صورت نبود پاسخ آنلاین API
WINDIRECT_MAINTENANCE_PERCENT = 5             # سازگاری با کدهای قدیمی
WINDIRECT_CEO_POOL_PERCENT = 50               # سهم ۵۰/۵۰ مدیرعامل و توسعه‌دهنده از استخر وینجاب
WINDIRECT_DEVELOPER_POOL_PERCENT = 50

# واریز خودکار تسهیم درآمد اشتراک وین دایرکت به کیف پول‌ها (مدیرعامل، توسعه‌دهنده، شریک تجاری و بازاریاب)
WINDIRECT_COMMISSION_PAYOUT_ENABLED = True

# ==================== کد معرف، هدیه توکن و تسهیم درآمد وین فوروارد ====================
WINFORWARD_BUYER_GIFT_TOKEN_PERCENT = 10      # +۱۰٪ توکن هدیه برای خریدار با کد معرف
WINFORWARD_REFERRER_GIFT_TOKEN_PERCENT = 5    # +۵٪ توکن هدیه برای صاحب کد معرف
WINFORWARD_SERVER_MAINTENANCE_PERCENT = 10    # ۱۰٪ هزینه نگهداری سیستم (بدون کسر هزینه API)
WINFORWARD_COMMISSION_PAYOUT_ENABLED = True   # واریز خودکار تسهیم درآمد وین فوروارد به کیف پول‌ها
