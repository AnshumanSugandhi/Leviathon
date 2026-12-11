import json,subprocess,os
from PIL import Image,ImageDraw
from concurrent.futures import ThreadPoolExecutor
C=json.load(open('work/clips.json'))
T=[0.3,1.5,3,4.5,6,7.5,9.5]
def job(c):
    fr=[]
    for t in T:
        t=min(t,c['dur']-0.1); o=f"work/thumbs/{c['id']}_{t:.1f}.jpg"
        if not os.path.exists(o): subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',c['path'],'-frames:v','1','-vf','scale=320:-1','-y',o])
        fr.append((t,o))
    return c['id'],fr
R=dict(ThreadPoolExecutor(8).map(job,C))
for s in range(0,70,6):
    ids=[c['id'] for c in C[s:s+6]]
    W=Image.new('RGB',(60+7*322,len(ids)*182),'white');d=ImageDraw.Draw(W)
    for r,i in enumerate(ids):
        d.text((4,r*182+80),i,fill='black')
        for j,(t,o) in enumerate(R[i]):
            W.paste(Image.open(o),(60+j*322,r*182)); d.text((62+j*322,r*182+2),f"{t:.1f}",fill='yellow')
    W.save(f'work/sheets/{ids[0]}.jpg',quality=80)
