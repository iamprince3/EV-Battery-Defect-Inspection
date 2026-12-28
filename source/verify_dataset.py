"""Independent output checks and labeled QA previews; leaves dataset PNGs intact."""
import argparse,json,hashlib,math
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
P=argparse.ArgumentParser()
P.add_argument("root")
P.add_argument("--qa-dir",default=None)
a=P.parse_args();root=Path(a.root)
out=Path(a.qa_dir) if a.qa_dir else root/"qa"
out.mkdir(parents=True,exist_ok=False)
manifest=json.loads((root/"dataset_manifest.json").read_text())
samples=manifest["samples"];images=sorted((root/"images").glob("*.png"));labels=sorted((root/"labels").glob("*.txt"))
assert len(images)==len(labels)==len(samples)
assert [p.stem for p in images]==[p.stem for p in labels]
classes={0:"thermal",1:"fastener"};counts={0:0,1:0};variants={}
qa=[]
colors={0:"#FF833A",1:"#31D9FF"};font=ImageFont.load_default()
for img_path,lab_path,s in zip(images,labels,samples):
    assert img_path.relative_to(root).as_posix()==s["image"].replace("\\","/")
    assert lab_path.relative_to(root).as_posix()==s["label"].replace("\\","/")
    with Image.open(img_path) as im:
        im.verify()
    im=Image.open(img_path).convert("RGB");assert im.size==(640,640)
    lines=[x.split() for x in lab_path.read_text().splitlines() if x.strip()]
    assert len(lines)==len(s["annotations"])
    cc={0:0,1:0};draw=ImageDraw.Draw(im)
    for raw,ann in zip(lines,s["annotations"]):
        assert len(raw)==5
        cl=int(raw[0]);assert cl in classes and cl==ann["class_id"]
        x,y,w,h=map(float,raw[1:]);assert all(math.isfinite(v) for v in (x,y,w,h))
        assert all(abs(v-e)<1e-6 for v,e in zip((x,y,w,h),ann["box"]))
        assert w>0 and h>0 and min(x-w/2,y-h/2)>=0 and max(x+w/2,y+h/2)<=1
        box=(round((x-w/2)*640),round((y-h/2)*640),round((x+w/2)*640),round((y+h/2)*640))
        assert min(box[2]-box[0],box[3]-box[1])>=6
        cc[cl]+=1;counts[cl]+=1;variants[ann["variant"]]=variants.get(ann["variant"],0)+1
        draw.rectangle(box,outline=colors[cl],width=2)
        short={"thermal_burn":"Burn","missing_expected_seat":"Missing seat","loose_tilted":"Loose"}[ann["variant"]]
        label=f'{short} {ann["object_id"]}'
        text_box=draw.textbbox((0,0),label,font=font)
        tx=min(box[0],640-text_box[2]-6);ty=max(0,box[1]-15)
        draw.rectangle((tx,ty,tx+text_box[2]+4,ty+13),fill="#131719")
        draw.text((tx+2,ty),label,fill=colors[cl],font=font)
    assert 2<=cc[0]<=5 and 1<=cc[1]<=3
    im.save(out/(img_path.stem+"_QA.png"))
    qa.append({"sample":img_path.stem,"counts":cc,"image_sha256":hashlib.sha256(img_path.read_bytes()).hexdigest(),"label_sha256":hashlib.sha256(lab_path.read_bytes()).hexdigest()})
thumb=Image.new("RGB",(1280,640*((len(qa)+1)//2)),(22,22,22))
for i,r in enumerate(qa):
    q=Image.open(out/(r["sample"]+"_QA.png"));thumb.paste(q,((i%2)*640,(i//2)*640))
thumb.thumbnail((1280,1920));thumb.save(out/"QA_contact_sheet.png")
result={"image_count":len(images),"label_count":len(labels),"verified_box_count":sum(counts.values()),"class_counts":counts,"variants":variants,"per_image":qa,"scope":"Independent PNG decode/dimensions, normalized label validation, manifest cross-check, QA overlays. Visual inspection separately required."}
(out/"output_verification.json").write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
