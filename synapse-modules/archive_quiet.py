"""Push rules for Telegram- and WhatsApp-like notifications.

Reactions to the user's own messages notify, as on Telegram, WhatsApp and Messenger: Synapse's default
.m.rule.reaction keeps every reaction quiet. Needs experimental_features: msc3664_enabled: true, for the rule to check
who sent the message reacted to.

Archived chats don't send push notifications, like WhatsApp's archive.

The bridges archive a chat by tagging it m.lowpriority for the user. Whenever a local user's tags of a room change, this
keeps a push rule in step: an override rule without actions while the room is tagged low priority, none otherwise.

The rule matches the room with event_property_is rather than event_match, the way Element mutes a room, so clients
and the Telegram bridge, which syncs Matrix mutes to Telegram, don't take an archived chat for a muted one.

homeserver.yaml:
  modules:
    - module: archive_quiet.ArchiveQuiet
"""
import logging

from synapse.module_api import ModuleApi


logger = logging.getLogger(__name__)

RULE_PREFIX = "org.interferolog.archived."
REACTION_RULE = "org.interferolog.reaction_to_own"
LOW_PRIORITY = "m.lowpriority"
# Synapse's priority class of override rules.
PRIORITY_CLASS_OVERRIDE = 5


class ArchiveQuiet:
    def __init__(self, config: dict, api: ModuleApi):
        self._api = api
        hs = api._hs
        self._store = hs.get_datastores().main
        self._push_rules_handler = hs.get_push_rules_handler()
        api.register_account_data_callbacks(on_account_data_updated=self.on_account_data_updated)
        # Rooms archived before the module ran.
        api.delayed_background_call(10_000, self._sync_all, desc="archive_quiet_sync_all")

    @staticmethod
    def parse_config(config: dict) -> dict:
        return config or {}

    async def on_account_data_updated(self, user_id: str, room_id: str | None, account_data_type: str, content: dict) -> None:
        if account_data_type != "m.tag" or room_id is None or not self._api.is_mine(user_id):
            return
        await self._apply(user_id, room_id, LOW_PRIORITY in (content.get("tags") or {}))

    async def _apply(self, user_id: str, room_id: str, archived: bool) -> None:
        rule_id = RULE_PREFIX + room_id
        try:
            rules = await self._store.get_push_rules_for_user(user_id)
            exists = any(rule.rule_id == rule_id for rule, _enabled in rules.rules())
            if archived == exists:
                return
            if archived:
                await self._store.add_push_rule(
                    user_id=user_id,
                    rule_id=rule_id,
                    priority_class=PRIORITY_CLASS_OVERRIDE,
                    conditions=[{"kind": "event_property_is", "key": "room_id", "value": room_id}],
                    actions=[],
                )
            else:
                await self._store.delete_push_rule(user_id, rule_id)
            self._push_rules_handler.notify_user(user_id)
        except Exception:
            logger.exception("Failed to update the archive push rule of %s in %s", user_id, room_id)

    async def _ensure_reaction_rule(self, user_id: str) -> None:
        rules = await self._store.get_push_rules_for_user(user_id)
        if any(rule.rule_id == REACTION_RULE for rule, _enabled in rules.rules()):
            return
        await self._store.add_push_rule(
            user_id=user_id,
            rule_id=REACTION_RULE,
            priority_class=PRIORITY_CLASS_OVERRIDE,
            conditions=[
                {"kind": "event_match", "key": "type", "pattern": "m.reaction"},
                {"kind": "im.nheko.msc3664.related_event_match", "rel_type": "m.annotation", "key": "sender", "pattern": user_id},
            ],
            actions=["notify", {"set_tweak": "sound", "value": "default"}],
        )
        self._push_rules_handler.notify_user(user_id)

    async def _sync_all(self) -> None:
        # Users who get push notifications, i.e. people rather than bots.
        pushers = await self._store.db_pool.simple_select_onecol(
            "pushers", None, "user_name", desc="archive_quiet_pushers"
        )
        for user_id in set(pushers):
            if self._api.is_mine(user_id):
                try:
                    await self._ensure_reaction_rule(user_id)
                except Exception:
                    logger.exception("Failed to add the reaction rule of %s", user_id)

        rows = await self._store.db_pool.simple_select_list(
            "room_tags", {"tag": LOW_PRIORITY}, ["user_id", "room_id"], desc="archive_quiet_sync_all"
        )
        for user_id, room_id in rows:
            if self._api.is_mine(user_id):
                await self._apply(user_id, room_id, True)
        logger.info("Archived rooms kept quiet: %d", len(rows))
