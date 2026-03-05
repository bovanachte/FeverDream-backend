import asyncio
import json
import logging

import firebase_admin
from firebase_admin import credentials, messaging

from app.core.config import settings

logger = logging.getLogger(__name__)


def _init_firebase() -> None:
    if firebase_admin._apps:
        return
    if not settings.FIREBASE_CREDENTIALS_JSON:
        logger.warning("FIREBASE_CREDENTIALS_JSON not set — FCM notifications disabled")
        return
    cred = credentials.Certificate(json.loads(settings.FIREBASE_CREDENTIALS_JSON))
    firebase_admin.initialize_app(cred)


async def send_fcm_multicast(
    tokens: list[str],
    title: str,
    body: str,
    data: dict[str, str],
) -> None:
    if not tokens:
        return

    _init_firebase()

    if not firebase_admin._apps:
        return  # credentials not configured, skip silently

    message = messaging.MulticastMessage(
        tokens=tokens,
        notification=messaging.Notification(title=title, body=body),
        data=data,
    )

    loop = asyncio.get_event_loop()
    response = await loop.run_in_executor(
        None, lambda: messaging.send_each_for_multicast(message)
    )

    if response.failure_count:
        for i, result in enumerate(response.responses):
            if not result.success:
                logger.warning("FCM send failed for token %s: %s", tokens[i], result.exception)
