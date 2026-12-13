from .base import (  # noqa: F401
    AccountInfo,
    Connection,
    IncomingItem,
    MediaFile,
    Provider,
    ProviderError,
    PublishResult,
)
from .bluesky import BlueskyProvider
from .demo import DemoProvider
from .linkedin import LinkedInProvider
from .mastodon import MastodonProvider
from .meta import FacebookProvider, InstagramProvider, WhatsAppProvider
from .telegram import TelegramProvider
from .threads import ThreadsProvider
from .tiktok import TikTokProvider
from .x import XProvider
from .youtube import YouTubeProvider

PROVIDERS: dict[str, type[Provider]] = {
    p.key: p
    for p in (
        FacebookProvider,
        InstagramProvider,
        ThreadsProvider,
        XProvider,
        LinkedInProvider,
        TikTokProvider,
        YouTubeProvider,
        TelegramProvider,
        BlueskyProvider,
        MastodonProvider,
        WhatsAppProvider,
        DemoProvider,
    )
}


def get_provider(key: str) -> Provider:
    try:
        return PROVIDERS[key]()
    except KeyError as exc:
        raise ProviderError(f"Unknown platform: {key}") from exc
