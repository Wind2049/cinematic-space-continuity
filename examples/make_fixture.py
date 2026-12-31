"""Emit a fictional two-shot dialogue and movement contract; no assets are included."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from continuity import canonical

def sample():
    data={
      "schema":"story-continuity/2",
      "scene":{"id":"example-room","revision":1,"units":"meters",
               "axes":{"x":"right","y":"forward","z":"up"},
               "axis":[[0,0],[4,0]],
               "objects":[{"id":"window","position":[2,5,1.8],"dimensions":[2,0.1,1.5],"heading":180,"evidence":"design"}]},
      "actors":[{"id":"visitor","height":1.7,"appearance_version":"v1"},{"id":"host","height":1.8,"appearance_version":"v1"}],
      "states":[],"transitions":[],
      "assets":[{"id":"geometry","role":"storyboard","version":"v1","sha256":"0"*64,"subject":"scene","allowed":["layout","camera"],"evidence":"design"},
                {"id":"visitor-look","role":"appearance","version":"v1","sha256":"1"*64,"subject":"visitor","allowed":["appearance"],"evidence":"design"}],
      "events":[{"id":"approach","actor":"visitor","kind":"action","interval":[0,2],"text":"Takes a short step toward the host."},
                {"id":"greeting","actor":"host","kind":"dialogue","interval":[2,4],"text":"Welcome in."}],
      "shots":[]
    }
    for actor,xs,facing,other in (('visitor',[0,1,1],0,'host'),('host',[4,4,4],180,'visitor')):
        for time,x in zip((0,2,4),xs):
            data["states"].append({"actor":actor,"time":time,"position":[x,0,0],"body_heading":facing,"head_heading":facing,"gaze":{"kind":"actor","target":other},"support":"ground","evidence":"design"})
        for start,end in ((0,2),(2,4)):
            mode="continuous" if actor=="visitor" and start==0 else "hold"
            data["transitions"].append({"actor":actor,"interval":[start,end],"mode":mode,"reason":"Explicit designed state transition."})
    for i,(start,end,eye,event) in enumerate(((0,2,[2,-6,1.6],"approach"),(2,4,[3,-4,1.7],"greeting")),1):
        cam={"position":eye,"target":[2,0,1.2],"up":[0,0,1],"horizontal_fov_deg":65,"aspect":1.777777778}
        data["shots"].append({"id":f"S{i}","interval":[start,end],"actors":["visitor","host"],"camera_start":cam.copy(),"camera_end":cam.copy(),
            "cut":{"intent":"same_side","reason":""},"visibility":{"visitor":{"state":"visible","evidence":"design"},"host":{"state":"visible","evidence":"design"}},
            "events":[event],"bindings":[{"asset":"geometry","use":"layout","subject":"scene"},{"asset":"visitor-look","use":"appearance","subject":"visitor"}],
            "background":[{"anchor":"window","depth":"far","state":"unknown","evidence":"unknown"}]})
    data["space_review"]={"status":"pending","space_sha256":canonical({k:data[k] for k in ("scene","actors","states","transitions")})}
    return data
if __name__=="__main__":
    print(json.dumps(sample(),indent=2,ensure_ascii=False))
