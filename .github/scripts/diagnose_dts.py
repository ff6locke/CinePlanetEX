import os,re
from pathlib import Path
p=Path(os.environ["PROJECT_ROOT"])/"app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s=p.read_text(encoding="utf-8")
print("SOURCE",p,"LEN",len(s))
for pat in ["handoffForDts","stopLibVlcHandoff","openLibVlcAt","resumeExoAfterVlcFailure","vlcHandoffActive","DTS_VIA_VLC","STATE_IDLE","setAudioTrack"]:
 print("\\n=== ",pat,"===")
 for m in list(re.finditer(re.escape(pat),s))[:8]:
  a=max(0,m.start()-450); b=min(len(s),m.end()+900)
  print(s[a:b].replace("\\r",""))
