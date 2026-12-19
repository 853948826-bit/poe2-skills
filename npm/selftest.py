
import asyncio
from pob_mcp.bridge import BridgeProcess
from pob_mcp.locate import locate_luajit, locate_pob
async def go():
    b = BridgeProcess(locate_pob(), locate_luajit()); await b.start()
    try:
        await b.call("new_build", {}, timeout=120)
        st = (await b.call("get_stats", {"fields": ["Life"]}, timeout=120))["stats"]
        assert st.get("Life", 0)>0
        for n in (2,1):
            await b.call("set_weapon_set", {"set":n})
            tree = await b.call("get_tree_state")
            import xml.etree.ElementTree as ET
            assert tree["activeWeaponSet"] == n and int(ET.fromstring(await b.snapshot()).find("Items").get("weaponSet")) == n
        saved = await b.call("save_build_code", {})
        assert saved["code"]
        await b.call("load_build_code", {"code": saved["code"]}, timeout=120)
        again = await b.call("get_stats", {"fields": ["Life"]}, timeout=120)
        assert st["Life"] == again["stats"]["Life"]
        print("PoB OK, life %s, weapon sets 2/1, share code OK" % st["Life"])
    finally:
        await b.stop()
asyncio.run(go())

