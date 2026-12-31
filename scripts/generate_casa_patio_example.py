"""Build the fictional «Casa Patio» IFC set and the plan shown on the start page.

    python scripts/generate_casa_patio_example.py           # rewrite the files
    python scripts/generate_casa_patio_example.py --check   # verify the committed files

Three original synthetic models share project coordinates: architecture,
drainage and furniture. The start page drawing is NOT hand drawn: it is the
geometry read back from the DXF files that the real plan compiler emits.
"""
import argparse,io,json,sys,uuid,zipfile
from pathlib import Path

import ezdxf
import ifcopenshell
import ifcopenshell.guid
from shapely.geometry import MultiPolygon,box
from shapely.ops import unary_union

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'frontend/public/examples/casa-patio'
DRAWING=ROOT/'frontend/src/components/studio/casaPatioDrawing.json'
sys.path.insert(0,str(ROOT/'backend'))
E_,I_=.2,.12  # exterior and interior wall thickness, metres
MANIFEST={'levels':[{'level':'Nivel 1','section_z':1.2,'band_bottom':0,'band_top':2.6}],'scale':75,'paper':'A3',
    'disciplines':{'casa-patio-arquitectura.ifc':'arquitectura','casa-patio-alcantarillado.ifc':'alcantarillado','casa-patio-mobiliario.ifc':'otra'},
    'confirm_common_coordinates':True}

WALLS=[
    # exterior perimeter, clockwise from the street (south) front
    (0,0,20,E_),(20-E_,0,20,12),(13.5,12-E_,20,12),(13.5,4.5-E_,13.5+E_,12),(8-E_,4.5-E_,13.5+E_,4.5),(8-E_,4.5-E_,8,12),(0,12-E_,8,12),(0,0,E_,12),
    # interior partitions
    (0,4.4,4.6,4.4+I_),(4.6,0,4.6+I_,4.4+I_),(8,0,8+I_,2.9),(8,2.78,15,2.9),(11.2,0,11.2+I_,2.9),(13.5,0,13.5+I_,2.9),
    (15,0,15+I_,8.6),(15,3.5,20,3.5+I_),(15,5.5,20,5.5+I_),(13.5,8.5,20,8.5+I_),
]
# x0,y0,x1,y1 openings; kind w=window, g=full glazing, o=clear passage
OPENINGS=[
    (1.2,-.1,3.6,.3,'w'),(8.9,-.1,10.5,.3,'w'),(12,-.1,12.8,.3,'w'),(16.4,-.1,18.8,.3,'w'),
    (-.1,1.4,.3,3.2,'w'),(-.1,6,.3,10.4,'w'),(1.4,11.7,6.4,12.1,'w'),
    (19.7,4.2,20.1,5,'w'),(19.7,6.2,20.1,7.9,'w'),(15.6,11.7,18.6,12.1,'w'),
    (7.7,5.2,8.1,11.2,'g'),(8.6,4.2,13,4.6,'g'),(13.4,9.4,13.8,11.4,'g'),(13.4,5.2,13.8,8,'g'),
    (4.5,2.9,4.8,4.1,'o'),(4.8,4.2,7.7,4.6,'o'),(13.4,3,13.8,4.2,'o'),
]
# hinge x,y, width, wall axis (h/v), leaf direction along the normal, opening direction along the wall
DOORS=[(5.6,E_,1.1,'h',1,1),(8.3,2.9,.8,'h',-1,1),(11.5,2.9,.7,'h',-1,1),(13.8,2.9,.7,'h',-1,1),
       (15,3.35,.8,'v',1,-1),(15,3.8,.7,'v',1,1),(15,7.6,.8,'v',1,-1),(13.9,8.5,.9,'h',1,1)]
ROOMS=[('01','Estar comedor',(.2,4.52,7.8,11.8)),('02','Cocina',(.2,.2,4.6,4.4)),('03','Acceso',(4.72,.2,8,4.3)),('04','Estudio',(8.12,.2,11.2,2.78)),
       ('05','Baño 1',(11.32,.2,13.5,2.78)),('07','Dormitorio 1',(15.12,.2,19.8,3.5)),('08','Baño 2',(15.12,3.62,19.8,5.5)),
       ('09','Dormitorio 2',(15.12,5.62,19.8,8.5)),('10','Dormitorio principal',(13.7,8.62,19.8,11.8))]
# rectangles x0,y0,x1,y1,z0,z1
FURNITURE=[
    ('Sofa',.7,9.9,3.3,10.8),('Sofa respaldo',.7,10.8,3.3,11),('Butaca',4.3,9.8,5.1,10.6),('Mesa centro',1.3,8.3,2.7,9),
    ('Mesa comedor',3.2,5.6,5.8,6.6),*[(f'Silla {i}',x,y,x+.45,y+.42) for i,(x,y) in enumerate([(3.4,5.1),(4.28,5.1),(5.15,5.1),(3.4,6.68),(4.28,6.68),(5.15,6.68)],1)],
    ('Mueble cocina sur',.25,.25,4.5,.85),('Mueble cocina norte',.25,.85,.85,4.3),('Isla',1.6,3,3.6,3.7),
    ('Escritorio',8.3,.3,10.9,.95),('Silla escritorio',8.55,1.05,9,1.5),
    ('Cama 1',18.75,.3,19.7,2.25),('Cama 1b',15.25,.3,16.2,2.25),('Closet 1',17.2,2.9,19.7,3.45),
    ('Cama 2',18.3,6.45,19.7,8.4),('Closet 2',15.2,5.7,17.2,6.25),
    ('Cama principal',17.9,9.75,19.75,11.3),('Velador sur',19.3,9.3,19.75,9.7),('Velador norte',19.3,11.35,19.75,11.75),('Closet principal',15.4,8.67,19.2,9.2),
]
FIXTURES=[('IfcSanitaryTerminal','WC 1',12.95,1.5,13.45,2.1),('IfcSanitaryTerminal','Lavamanos 1',12.95,.7,13.45,1.25),('IfcSanitaryTerminal','Ducha 1',11.35,.25,12.25,1.15),
    ('IfcSanitaryTerminal','WC 2',16.55,3.65,16.95,4.3),('IfcSanitaryTerminal','Lavamanos 2',15.8,3.65,16.35,4.1),('IfcSanitaryTerminal','Tina',18.1,4.7,19.75,5.45),
    ('IfcSanitaryTerminal','Lavaplatos',1.9,.3,2.7,.75)]
P=.05
def run(name,x0,y0,x1,y1):
    return ('IfcPipeSegment',name,min(x0,x1)-P,min(y0,y1)-P,max(x0,x1)+P,max(y0,y1)+P)
# schematic branches to a street manhole; not a hydraulic design
PIPES=[run('Colector',2.3,-1.2,18.9,-1.2),run('Ramal cocina',2.3,-1.2,2.3,.3),run('Ramal ducha 1',11.8,-1.2,11.8,.3),run('Ramal bano 1',13.2,-1.2,13.2,1.5),
    run('Ramal bano 2',16.75,-1.2,16.75,3.65),run('Ramal tina',18.9,-1.2,18.9,4.7)]
CHAMBERS=[('IfcDistributionChamberElement','Camara '+str(i),x-.3,-1.5,x+.3,-.9) for i,x in enumerate((2.3,13.2,18.9),1)]


class Model:
    """Small deterministic IFC4 writer: identical input gives identical bytes."""
    def __init__(self,name):
        self.name=name;self.count=0;self.f=f=ifcopenshell.file(schema='IFC4')
        self.origin=f.createIfcCartesianPoint((0.,0.,0.))
        self.axes=f.createIfcAxis2Placement3D(self.origin)
        self.up=f.createIfcDirection((0.,0.,1.))
        self.context=f.createIfcGeometricRepresentationContext(None,'Model',3,1e-5,self.axes)
        units=f.createIfcUnitAssignment([f.createIfcSIUnit(None,'LENGTHUNIT',None,'METRE'),f.createIfcSIUnit(None,'PLANEANGLEUNIT',None,'RADIAN')])
        project=f.createIfcProject(self.guid(),None,'Casa Patio (ficticia)',None,None,None,None,[self.context],units)
        site=f.createIfcSite(self.guid(),None,'Sitio ficticio');building=f.createIfcBuilding(self.guid(),None,'Casa Patio')
        self.storey=f.createIfcBuildingStorey(self.guid(),None,'Nivel 1')
        for parent,child in ((project,site),(site,building),(building,self.storey)):f.createIfcRelAggregates(self.guid(),None,None,None,parent,[child])
        self.items=[]
    def guid(self):
        self.count+=1
        return ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL,f'edivetra-casa-patio/{self.name}/{self.count}').hex)
    def polyline(self,ring):
        return self.f.createIfcPolyline([self.f.createIfcCartesianPoint((round(x,4),round(y,4))) for x,y in ring])
    def solid(self,kind,name,polygon,z0,z1,**extra):
        f=self.f;outer=self.polyline(polygon.exterior.coords)
        profile=f.createIfcArbitraryProfileDefWithVoids('AREA',None,outer,[self.polyline(r.coords) for r in polygon.interiors]) if polygon.interiors else f.createIfcArbitraryClosedProfileDef('AREA',None,outer)
        body=f.createIfcExtrudedAreaSolid(profile,f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.,0.,float(z0)))),self.up,float(z1-z0))
        shape=f.createIfcProductDefinitionShape(None,None,[f.createIfcShapeRepresentation(self.context,'Body','SweptSolid',[body])])
        item=f.create_entity(kind,GlobalId=self.guid(),Name=name,ObjectPlacement=f.createIfcLocalPlacement(None,self.axes),Representation=shape,**extra)
        if kind=='IfcSpace':f.createIfcRelAggregates(self.guid(),None,None,None,self.storey,[item])
        else:self.items.append(item)
    def text(self):
        f=self.f;f.createIfcRelContainedInSpatialStructure(self.guid(),None,None,None,self.items,self.storey)
        f.header.file_name.name=self.name;f.header.file_name.time_stamp='2026-12-31T00:00:00'
        return f.to_string().encode()


def door_boxes(d):
    x,y,w,axis,normal,along=d;t=.05;cut=.3 if y==E_ else .13  # exterior walls are thicker
    if axis=='h':
        gap=box(min(x,x+along*w),y-cut,max(x,x+along*w),y+cut);leaf=box(min(x,x+along*t),min(y,y+normal*w),max(x,x+along*t),max(y,y+normal*w))
    else:
        gap=box(x-cut,min(y,y+along*w),x+cut,max(y,y+along*w));leaf=box(min(x,x+normal*w),min(y,y+along*t),max(x,x+normal*w),max(y,y+along*t))
    return gap,leaf

def architecture():
    m=Model('casa-patio-arquitectura.ifc')
    solid=unary_union([box(*w) for w in WALLS])
    solid=solid.difference(unary_union([box(*o[:4]) for o in OPENINGS]+[door_boxes(d)[0] for d in DOORS]))
    parts=sorted(solid.geoms if isinstance(solid,MultiPolygon) else [solid],key=lambda p:p.bounds)
    for i,part in enumerate(parts,1):m.solid('IfcWall',f'Muro {i:02}',part,0,2.6)
    for i,(x0,y0,x1,y1,kind) in enumerate(OPENINGS,1):
        if kind=='o':continue
        horizontal=x1-x0>y1-y0;cx,cy=(x0+x1)/2,(y0+y1)/2;panes=2 if kind=='g' else 1
        z0,z1=(0,2.4) if kind=='g' else (.9,2.1)
        for n in range(panes):  # sliding glazing overlaps in two tracks
            s=(n-(panes-1)/2)*.06
            if horizontal:
                mid=(x1-x0)/panes;pane=box(x0+n*mid,cy-.03+s,x0+(n+1)*mid,cy+.03+s)
            else:
                mid=(y1-y0)/panes;pane=box(cx-.03+s,y0+n*mid,cx+.03+s,y0+(n+1)*mid)
            m.solid('IfcWindow',f'Ventana {i:02}-{n+1}',pane,z0,z1)
    for i,d in enumerate(DOORS,1):m.solid('IfcDoor',f'Puerta {i:02}',door_boxes(d)[1],0,2.1)
    for number,label,rect in ROOMS:m.solid('IfcSpace',number,box(*rect),0,2.6,LongName=label)
    return m.text()

def simple(name,rows):
    m=Model(name)
    for kind,label,x0,y0,x1,y1 in rows:m.solid(kind,label,box(x0,y0,x1,y1),0,.5)
    return m.text()

def sources():
    return {'casa-patio-arquitectura.ifc':architecture(),
        'casa-patio-alcantarillado.ifc':simple('casa-patio-alcantarillado.ifc',FIXTURES+PIPES+CHAMBERS),
        'casa-patio-mobiliario.ifc':simple('casa-patio-mobiliario.ifc',[('IfcFurnishingElement',*row) for row in FURNITURE])}

def drawing(files):
    """Compile with the product engine and read the geometry back from its DXF output."""
    from app.core.plan_compiler import compile_plans
    package=compile_plans(list(files.items()),MANIFEST)
    layers={};labels=[]
    with zipfile.ZipFile(io.BytesIO(package)) as z:
        for sheet in sorted(n for n in z.namelist() if n.endswith('.dxf')):
            for e in ezdxf.read(io.StringIO(z.read(sheet).decode())).modelspace():
                if e.dxftype()=='LINE':
                    segment=[round(v,3) for v in (e.dxf.start.x,e.dxf.start.y,e.dxf.end.x,e.dxf.end.y)]
                    layers.setdefault(e.dxf.layer,set()).add(tuple(segment))
                elif e.dxftype()=='TEXT' and sheet.endswith('arquitectura.dxf'):
                    p=e.get_placement()[1];labels.append([e.dxf.text,round(p.x,3),round(p.y,3)])
    return {'source':'DXF de compile_plans, scripts/generate_casa_patio_example.py','scale':MANIFEST['scale'],
        'layers':{k:sorted(v) for k,v in sorted(layers.items())},'labels':sorted(labels)}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--check',action='store_true');args=parser.parse_args()
    files=sources();plan=json.loads(json.dumps(drawing(files)))
    if args.check:
        for name,data in files.items():assert (OUT/name).read_bytes()==data,f'{name} differs from its generator'
        assert json.loads(DRAWING.read_text())==plan,'Start page drawing differs from compiler output'
        print('PASS: Casa Patio sources and drawing match generator and compiler output');return
    OUT.mkdir(parents=True,exist_ok=True);DRAWING.parent.mkdir(parents=True,exist_ok=True)
    for name,data in files.items():(OUT/name).write_bytes(data)
    DRAWING.write_text(json.dumps(plan,ensure_ascii=False,separators=(',',':'))+'\n')
    print({k:len(v) for k,v in plan['layers'].items()},len(plan['labels']),DRAWING.stat().st_size)
if __name__=='__main__':main()
