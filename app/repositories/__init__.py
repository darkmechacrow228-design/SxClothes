from app.repositories.billing import (  # noqa: F401
    PaymentRepository, PromoRepository, QuotaRepository, ReferralRepository,
    SubscriptionRepository,
)
from app.repositories.platform import (  # noqa: F401
    AIUsageRepository, AnalyticsRepository, AuditRepository, NotificationRepository,
    SupportRepository, UserStatsRepository,
)
from app.repositories.recommendations import (  # noqa: F401
    OutfitRepository, PreferenceRepository, RequestRepository,
)
from app.repositories.users import UserRepository  # noqa: F401
from app.repositories.wardrobe import (  # noqa: F401
    BrandRepository, MediaRepository, WardrobeRepository,
)
