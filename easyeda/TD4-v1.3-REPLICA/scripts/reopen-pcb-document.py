from __future__ import annotations

import json
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def main() -> None:
    code = f"""
const oldTab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
const closed = oldTab ? await eda.dmt_EditorControl.closeDocument(oldTab) : false;
const newTab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
const activated = newTab ? await eda.dmt_EditorControl.activateDocument(newTab) : false;
return {{oldTab, closed, newTab, activated}};
"""
    request = urllib.request.Request(
        BRIDGE_URL,
        data=json.dumps({"code": code}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if not payload.get("success"):
        raise RuntimeError(payload.get("error", "嘉立创 EDA API 返回失败"))
    print(json.dumps(payload["result"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
