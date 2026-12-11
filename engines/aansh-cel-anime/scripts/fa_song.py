import json,re,torch,torchaudio
from torchaudio.pipelines import MMS_FA as B
lines=[l.strip() for l in open('lyrics.txt') if l.strip()]
toks=[];own=[]
for li,l in enumerate(lines):
    for wi,w in enumerate(l.split()):
        t=re.sub('[^a-z]','',w.lower())
        # singer-friendly spellings
        t=t.replace('ee','i').replace('oo','u').replace('aa','a')
        toks.append(t);own.append((li,wi))
wav,sr=torchaudio.load('sep/htdemucs/song/vocals.wav');wav=wav.mean(0,keepdim=True)
wav=torchaudio.functional.resample(wav,sr,16000);sr=16000
m=B.get_model(with_star=True);tk=B.get_tokenizer();al=B.get_aligner()
CH,CTX=30*sr,2*sr;ems=[];L=wav.size(1);a=0
with torch.inference_mode():
    while a<L:
        lo=max(0,a-CTX);hi=min(L,a+CH+CTX);em,_=m(wav[:,lo:hi]);fps=em.size(1)/((hi-lo)/sr)
        f0=int(round((a-lo)/sr*fps));f1=f0+int(round(min(CH,L-a)/sr*fps));ems.append(em[:,f0:f1]);a+=CH
em=torch.cat(ems,1);r=L/sr/em.size(1)
sp=al(em[0],tk(toks))
out=[]
for k,s in enumerate(sp):
    li,wi=own[k];out.append({'l':li,'i':wi,'w':lines[li].split()[wi],'s':round(s[0].start*r,2),'e':round(s[-1].end*r,2)})
json.dump(out,open('words.json','w'),indent=0)
for li,l in enumerate(lines):
    ws=[o for o in out if o['l']==li];print(f"{ws[0]['s']:7.2f}-{ws[-1]['e']:7.2f} {l}")
