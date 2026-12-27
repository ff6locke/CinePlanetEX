import os,re
from pathlib import Path
root=Path(os.environ["PROJECT_ROOT"])
for rel in [
 "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt",
 "app/src/main/java/com/cineplanetex/oktv/playback/CinePlanetLibVlcEngine.kt",
 "app/src/main/java/com/cineplanetex/oktv/playback/CinePlanetHeaderRelay.kt",
]:
 p=root/rel
 print("\\n===== SOURCE FILE:",rel,"exists=",p.exists(),"=====")
 if not p.exists(): continue
 s=p.read_text(encoding="utf-8")
 if rel.endswith("MainActivity.kt"):
  print("LEN",len(s))
  for pat in ["private fun handoffForDts","private fun startLibVlcHandoff","private fun continueLibVlcHandoff","private fun openLibVlcAt","private fun stopLibVlcHandoff"]:
   m=re.search(re.escape(pat),s)
   print("\\n---",pat,"---")
   if m: print(s[m.start():min(len(s),m.start()+6500)])
 elif rel.endswith("CinePlanetLibVlcEngine.kt"):
  print(s)
 else:
  print(s[:12000])
