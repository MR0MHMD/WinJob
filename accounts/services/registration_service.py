from django.db import transaction
from accounts.models import CustomUser
from advertisers.models import AdvertiserProfile
from influencers.models import InfluencerProfile
from content_team.models import ContentTeam, ContentTeamMember, TeamJoinRequest
from core.utils.utils import generate_random_slug


class RegistrationService:

    @staticmethod
    @transaction.atomic
    def register_basic_user(phone_number, password=None, nickname=None):
        """ثبت‌نام یکپارچه وینجاب بدون تحمیل نقش اینفلوئنسر مارکتینگ."""
        if CustomUser.objects.filter(phone_number=phone_number).exists():
            raise ValueError("این شماره تلفن قبلاً ثبت شده است")

        user = CustomUser.objects.create_user(
            phone_number=phone_number,
            password=password,
            nickname=nickname,
        )
        return user

    @staticmethod
    @transaction.atomic
    def activate_advertiser_profile(user, business_name=None):
        """فعال‌سازی در لحظه (On-Demand) پنل تبلیغ‌دهنده وین ادز برای کاربر فعلی."""
        existing = getattr(user, "advertiser_profile", None)
        if existing is not None:
            return existing
        return AdvertiserProfile.objects.create(
            user=user,
            business_name=(business_name or user.nickname or f"user-{user.phone_number}").strip(),
        )

    @staticmethod
    @transaction.atomic
    def activate_influencer_profile(user):
        """فعال‌سازی در لحظه (On-Demand) پنل ناشر وین ادز برای کاربر فعلی."""
        existing = getattr(user, "influencer_profile", None)
        if existing is not None:
            return existing
        return InfluencerProfile.objects.create(user=user)

    @staticmethod
    @transaction.atomic
    def activate_content_team_profile(user, create_new_team=False, team_name="", team_slug=""):
        """فعال‌سازی در لحظه (On-Demand) پنل تیم تولید محتوا (وین مدیا) برای کاربر فعلی."""
        existing = getattr(user, "team_member", None)
        if existing is not None:
            return existing, False

        if create_new_team:
            clean_name = (team_name or "").strip()
            if not clean_name:
                raise ValueError("لطفاً نام تیم تولید محتوای خود را وارد کنید.")
            team = ContentTeam.objects.create(
                name=clean_name,
                slug=generate_random_slug(),
                is_active=True,
            )
            member = ContentTeamMember.objects.create(
                user=user,
                team=team,
                role=ContentTeamMember.Role.MANAGER,
                is_active=True,
            )
            return member, False

        clean_slug = (team_slug or "").strip()
        if not clean_slug:
            raise ValueError("لطفاً شناسه تیم را وارد کنید یا گزینه ساخت تیم جدید را انتخاب کنید.")
        team = ContentTeam.objects.filter(slug=clean_slug, is_active=True).first()
        if not team:
            raise ValueError("تیم تولید محتوایی با این شناسه یافت نشد.")
        TeamJoinRequest.objects.get_or_create(
            user=user,
            team=team,
            defaults={"status": "pending"},
        )
        return None, True

    @staticmethod
    @transaction.atomic
    def register_advertiser(phone_number, password=None, nickname=None, **profile_data):
        if CustomUser.objects.filter(phone_number=phone_number).exists():
            raise ValueError("این شماره تلفن قبلاً ثبت شده است")

        user = CustomUser.objects.create_user(
            phone_number=phone_number,
            password=password,
            nickname=nickname,
        )

        advertiser = AdvertiserProfile.objects.create(
            user=user,
            business_name=nickname or f"user-{phone_number}",
            **profile_data,
        )

        return user, advertiser

    @staticmethod
    @transaction.atomic
    def register_influencer(phone_number, password=None, nickname=None, **profile_data):
        if CustomUser.objects.filter(phone_number=phone_number).exists():
            raise ValueError("این شماره تلفن قبلاً ثبت شده است")

        user = CustomUser.objects.create_user(
            phone_number=phone_number,
            password=password,
            nickname=nickname,
        )

        influencer = InfluencerProfile.objects.create(
            user=user,
            **profile_data,
        )

        return user, influencer

    @staticmethod
    @transaction.atomic
    def register_team_member(phone_number, password, nickname, team, is_manager=False):
        if CustomUser.objects.filter(phone_number=phone_number).exists():
            raise ValueError("این شماره تلفن قبلاً ثبت شده است")

        user = CustomUser.objects.create_user(
            phone_number=phone_number,
            password=password,
            nickname=nickname,
        )

        team_role = ContentTeamMember.Role.MANAGER if is_manager else ContentTeamMember.Role.OTHER

        team_member = ContentTeamMember.objects.create(
            user=user,
            team=team,
            role=team_role,
            is_active=True,
        )

        return user, team_member
