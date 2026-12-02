import unreal
unreal.log("SMOKE engine=" + unreal.SystemLibrary.get_engine_version())
assets = unreal.EditorAssetLibrary.list_assets("/Game", recursive=True)
unreal.log("SMOKE assets=%d" % len(assets))
for a in assets[:8]:
    unreal.log("SMOKE " + a)
