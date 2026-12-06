from typing import List, Optional
from dataclasses import replace
from injector import inject

from api.CharacterApi import CharacterApi
from area.Area import Area
from area.Room import Room
from util.GenericUtil import GenericUtil
from player.Character import Character
from server.LoggerFactory import LoggerFactory
from server.connection.ConnectionManager import ConnectionManager
from server.connection.TelnetConnection import TelnetConnection
from server.protocol.Message import Message, MessageType
from server.session.SessionHandler import SessionHandler
from server.session.SessionState import SessionStatus


class MessageBus:
    """
    Central message routing system.
    Handles sending messages to characters, rooms, areas, and broadcasts.
    """

    @inject
    def __init__(self, connection_manager: ConnectionManager, session_handler: SessionHandler):
        self.__name__ = "MessageBus"
        self.logger = LoggerFactory.get_logger(self.__name__)
        self.connection_manager = connection_manager
        self.session_handler = session_handler

    @staticmethod
    def text_to_message(text: str) -> Message:
        return Message(MessageType.GAME, data={"text": text})

    async def send_to_character(self, character_id: str, message: Message, *, paginate: bool = False) -> bool:
        if message.type == MessageType.GAME and isinstance(message.data, dict):
            text = message.data.get("text")
            if callable(getattr(text, "for_recipient", None)):
                message = replace(message, data={**message.data, "text": text.for_recipient(character_id)})
        connection = self.connection_manager.get_connection_by_character(character_id)
        if connection and not connection.is_closed():
            try:
                session = self.session_handler.get_session_by_character(character_id)
                if (paginate and session is not None and message.type == MessageType.GAME
                        and isinstance(message.data, dict) and not session.metadata.get("paging_active", False)):
                    text = str(message.data.get("text", "") or "")
                    scroll_lines = CharacterApi.scroll_line_limit(session.character)

                    if text and scroll_lines > 0:
                        pages = self._split_into_pages(text, scroll_lines)
                        if len(pages) > 1:
                            session.metadata["paging_active"] = True
                            session.metadata["paging_queue"] = pages[1:]
                            message = self.text_to_message(pages[0] + "\r\n[Hit Enter to continue]\r\n")

                await connection.send_message(message)
                self._record_message_spacing(session, message)
                await self._mirror_snoop_output(session, message)
                self.logger.debug(f"Successfully sent message to character {character_id}")
                return True
            except Exception as e:
                self.logger.error(f"Failed to send message to character {character_id}: {e}", exc_info=True)
                return False
        else:
            self.logger.warning(f"No active connection found for character {character_id}")
            self.logger.warning(f"Message would have been: {message.type.name} {message.data}")
        return False

    async def send_notifications(self, notices: list[tuple[Character, str]], registry_service) -> None:
        """Deliver a server notice batch, then refresh each recipient's prompt once."""
        recipients = {}
        for character, text in notices:
            if text and await self.send_to_character(character.id, self.text_to_message(text)):
                recipients[str(character.id)] = character
        for character in recipients.values():
            room = registry_service.room_registry.get_or_none(id=character.room_id)
            if room is None:
                continue
            area = registry_service.area_registry.get_or_none(id=room.area_id)
            if area is not None:
                await self.send_prompt(character, area, room)

    async def send_to_room(self, message: Message, in_room: List[Character]) -> None:
        for character in in_room:
            await self.send_to_character(character.id, message)

    async def send_to_area(self, area_id: str, message: Message) -> int:
        count = 0
        sessions = self.session_handler.get_playing_sessions()

        for session in sessions:
            if session.character.area_id == area_id:
                await self.send_to_character(session.character.id, message)
                count += 1

        return count

    async def send_prompt(self, character: Character, area: Area, room: Room) -> bool:
        session = self.session_handler.get_session_by_character(character.id)
        if session and session.metadata.get("paging_active", False):
            return True

        comm_raw = GenericUtil.to_int(character.status_flags.comm, 0)
        if comm_raw > 0 and (comm_raw & 8192) == 0:  # COMM_PROMPT
            return True

        connection = self.connection_manager.get_connection_by_character(character.id)
        if connection and isinstance(connection, TelnetConnection):
            try:
                message = character.prompt_format.render_prompt(SessionStatus.PLAYING, character, room, area)
                if isinstance(message.data, dict):
                    text = str(message.data.get("text", "") or "")
                    message.data["text"] = "\r\n" + text.lstrip("\r\n")
                await connection.send_message(message)
                self._record_message_spacing(session, message)
                await self._mirror_snoop_output(session, message)
                return True
            except Exception as e:
                self.logger.error(f"Failed to send prompt to character {character.id}: {e}", exc_info=True)
                return False
        return False

    async def broadcast(self, message: Message, exclude_character_ids: Optional[List[str]] = None) -> int:
        exclude = exclude_character_ids or []
        count = 0
        for character in self.get_active_players():
            if character and character.id not in exclude:
                if await self.send_to_character(character.id, message):
                    count += 1

        return count

    def get_active_players(self) -> List[Character]:
        active_players = []
        for session in self.session_handler.get_playing_sessions():
            if session.character:
                active_players.append(session.character)
        return active_players

    async def mirror_snoop_input(self, session, command_text: str) -> None:
        if session is None:
            return
        await self._send_snoop_text(session, f"% {command_text}\r\n")

    async def _mirror_snoop_output(self, session, message: Message) -> None:
        if session is None or message.type != MessageType.GAME or not isinstance(message.data, dict):
            return
        text = str(message.data.get("text", "") or "")
        if not text:
            return
        character = session.character
        name = "" if character is None else str(character.name or "")
        await self._send_snoop_text(session, f"{name}> {text}")

    async def _send_snoop_text(self, snooped_session, text: str) -> None:
        snooper_session_id = str((snooped_session.metadata or {}).get("snoop_by_session_id", "") or "")
        if not snooper_session_id or not text:
            return

        snooper_session = self.session_handler.get_session(snooper_session_id)
        if snooper_session is None:
            return

        connection = self.connection_manager.get_connection(snooper_session_id)
        if connection is None or connection.is_closed():
            return

        message = self.text_to_message(text)
        try:
            await connection.send_message(message)
            self._record_message_spacing(snooper_session, message)
        except Exception as e:
            self.logger.error(f"Failed to send snoop output to session {snooper_session_id}: {e}", exc_info=True)

    @staticmethod
    def _split_into_pages(text: str, max_lines: int) -> list[str]:
        if max_lines <= 0:
            return [text]
        lines = text.splitlines(keepends=True)
        if not lines:
            return [text]
        pages = ["".join(lines[i:i + max_lines]) for i in range(0, len(lines), max_lines)]
        while len(pages) > 1 and not pages[-1].strip():
            pages.pop()
        return pages

    @staticmethod
    def _record_message_spacing(session, message: Message) -> None:
        if session is None:
            return
        session.metadata["last_trailing_breaks"] = MessageBus._message_trailing_breaks(message)

    @staticmethod
    def _message_trailing_breaks(message: Message) -> int:
        text = ""
        if isinstance(message.data, dict):
            text = str(message.data.get("text", "") or "")
        if not text.endswith("\r\n"):
            text += "\r\n"

        count = 0
        idx = len(text)
        while idx > 0:
            if text[max(0, idx - 2):idx] == "\r\n":
                count += 1
                idx -= 2
                continue
            if text[idx - 1] in ("\r", "\n"):
                count += 1
                idx -= 1
                continue
            break
        return count
