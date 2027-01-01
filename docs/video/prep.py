from PIL import Image,ImageChops
import json,numpy as np
o={}
for c,t,_ in json.load(open('assets/v2/index.json')):
    A,B=[Image.open(f'assets/{p}/{c}.png').convert('RGB') for p in('p1','p2')]
    d=np.array(ImageChops.difference(A,B).convert('L'))>24; boxes=[]
    for y,x in np.argwhere(d):
        b=[x,y,x,y]; i=0
        while i<len(boxes):
            a=boxes[i]
            if a[0]-40<=b[2] and b[0]-40<=a[2] and a[1]-40<=b[3] and b[1]-40<=a[3]: b=[min(a[0],b[0]),min(a[1],b[1]),max(a[2],b[2]),max(a[3],b[3])]; boxes.pop(i); i=0
            else: i+=1
        boxes.append(b)
    o[c]=[[round(float(v)/s,4) for v,s in zip(b,(1200,849,1200,849))] for b in boxes] or None
    for p,im in(('p1',A),('p2',B)): im.point(lambda v:int(255*(v/255)**2.6)).save(f'assets/{p}/{c}.png')
json.dump(o,open('assets/diff.json','w')); print({k:v for k,v in o.items() if v})
