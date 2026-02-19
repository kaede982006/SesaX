from __future__ import annotations

from typing import Final


# 문서에서 예로 든 perm 키를 discord.py 권한명으로 매핑
# (사용자는 discord.py 권한명(예: view_channel)도 그대로 사용할 수 있음)
PERMISSION_ALIASES: Final[dict[str, str]] = {
    "enableMessage": "send_messages",
    "enableViewChannel": "view_channel",
    "enableConnect": "connect",
    "enableSpeak": "speak",
    "enableEmbedLinks": "embed_links",
    "enableAttachFiles": "attach_files",
    "enableAddReactions": "add_reactions",
    "enableManageMessages": "manage_messages",
    "enableManageChannels": "manage_channels",
    "enableManageRoles": "manage_roles",
    "enableManageWebhooks": "manage_webhooks",
}

