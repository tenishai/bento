"""Give Chat its connection to kobo (phase 80, run in the open-webui container).

argv: Chat's address, kobo's MCP address, `none` or `oauth_2.1`, `on` (ergon and its setup helper),
`ergon` (ergon alone) or `off`, and which to write: `kobo`, `ergon` or `kobo,ergon`. Phase 80 asks for
one only when its settings changed, so a connection a person edited or removed in Chat stays as they
left it.
"""
import asyncio
import os
import sys

from open_webui.models.config import Config
from open_webui.utils.oauth import encrypt_data, get_oauth_client_info_with_dynamic_client_registration

# kobo serves 49 tools, about 18,000 tokens of every message. These ten cover making an agent,
# teaching it and talking to it, and fit a small model. The list is editable in Chat.
TOOLS = ("kobo_whoami,kobo_list_agents,kobo_get_agent,kobo_list_personas,kobo_list_skills,"
         "kobo_create_agent,kobo_get_build_log,kobo_chat,kobo_teach,kobo_agent_activity")


HELPER = "http://ergon-setup.ergon-setup.svc.cluster.local:8090/work/setup/mcp"
ERGON = "http://127.0.0.1:9099/ergon"   # Chat's door, which answers for ergon until it is installed


def ergon(auth: str, setup: str) -> list[dict]:
    """With sign-in Chat passes on the person's own; with none it holds the two servers' tokens."""
    out = []
    for name, about, url, key in (("ergon-setup", "Set up ergon and change its workers", HELPER, "ERGON_SETUP_TOKEN"),
                                  ("ergon", "Give ergon's workers work and see how it goes", ERGON, "ERGON_SERVE_TOKEN")):
        if setup == "off" or (setup == "ergon" and name != "ergon"):
            continue
        way = {"auth_type": "bearer", "key": os.environ[key]} if auth == "none" else {"auth_type": "system_oauth", "key": ""}
        out.append({"url": url, "path": "", "type": "mcp", **way, "info": {"id": name, "name": name, "description": about},
                    "config": {"enable": True, "access_grants": []}})
    return out


async def main(chat: str, url: str, auth: str, setup: str, parts: str) -> None:
    # Two settings that follow the box, not the person. Chat keeps both in its database after the
    # first start, where the environment no longer reaches them.
    await Config.upsert({"webui.url": chat, "ui.enable_login_form": auth == "none"})
    ours = (["kobo"] if "kobo" in parts else []) + (["ergon-setup", "ergon"] if "ergon" in parts else [])
    now = [c for c in await Config.get("tool_server.connections", []) or [] if (c.get("info") or {}).get("id") not in ours]
    if "kobo" in parts:
        info = {"id": "kobo", "name": "kobo", "description": "Create, teach and talk to the room's agents"}
        if auth == "oauth_2.1":
            client = await get_oauth_client_info_with_dynamic_client_registration(None, "mcp:kobo", url)
            info["oauth_client_info"] = encrypt_data(client.model_dump(mode="json"))
        now.append({"url": url, "path": "", "type": "mcp", "auth_type": auth, "key": "", "info": info,
                    "config": {"enable": True, "function_name_filter_list": TOOLS, "access_grants": []}})
    if "ergon" in parts:
        now += (new := ergon(auth, setup))
        # The tools a conversation starts with. Chat keeps these too, so a box from before ergon's
        # tools would go on without them.
        start = await Config.get("models.default_metadata", None) or {}
        tools = [t for t in start.get("toolIds") or [] if t not in ("server:mcp:ergon-setup", "server:mcp:ergon")]
        await Config.upsert({"models.default_metadata": {**start, "toolIds": tools + [f"server:mcp:{c['info']['id']}" for c in new]}})
    await Config.upsert({"tool_server.connections": now})
    print(f"Chat is connected: {parts} ({auth})")


asyncio.run(main(*sys.argv[1:6]))
