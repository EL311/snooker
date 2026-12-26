"""Build self-contained SI OpenUSD pool equipment and a PhysX break layer."""
from pathlib import Path
from math import sin, cos, tan, pi, radians, sqrt, degrees
import numpy as np
import shapely as sh
from matplotlib.textpath import TextPath
from matplotlib.font_manager import FontProperties
from pxr import Usd, UsdGeom as Geo, UsdShade as Shade, UsdPhysics as Ph, UsdLux, Gf, Sdf, Vt

OUT = Path(__file__).resolve().parents[1]
X, Y, Z = 1.7845, .889, .815
D, M = .0525, .142
R, H = D/2, .635*D
CORNER, SIDE = .092, .099
HZ = 960
A = np.array
S = Usd.Stage.CreateInMemory()
T = Sdf.ValueTypeNames
W = '/World'
B, L, P = W+'/Table', W+'/Looks', W+'/PhysicsMaterials'
def init(stage):
    Geo.SetStageUpAxis(stage, Geo.Tokens.z)
    Geo.SetStageMetersPerUnit(stage, 1.)
    Ph.SetStageKilogramsPerUnit(stage, 1.)
    stage.SetTimeCodesPerSecond(60)
    stage.SetFramesPerSecond(60)
    stage.SetStartTimeCode(0)
    stage.SetEndTimeCode(1200)
def xf(path, loc=None):
    o = Geo.Xform.Define(S,path)
    if loc is not None: o.AddTranslateOp().Set(Gf.Vec3d(*loc))
    return o
init(S)
S.SetDefaultPrim(xf(W).GetPrim())
for path in [B,W+'/Balls',W+'/Studio',W+'/Views']: xf(path)
for path in [L,P]: Geo.Scope.Define(S,path)

def phys(p, name, **values):
    p.AddAppliedSchema('Physx'+name+'API')
    for key,v in values.items():
        typ = {'bool':T.Bool, 'int':T.Int, 'float':T.Float, 'str':T.Token}[type(v).__name__]
        if key=='timeStepsPerSecond': typ=T.UInt
        attr = p.CreateAttribute('physx'+name+':'+key,typ,custom=False,
             variability=Sdf.VariabilityUniform if typ==T.Token else Sdf.VariabilityVarying)
        attr.Set(v)
scene=Ph.Scene.Define(S,W+'/PhysicsScene')
scene.CreateGravityDirectionAttr((0,0,-1))
scene.CreateGravityMagnitudeAttr(9.81)
phys(scene.GetPrim(),'Scene',timeStepsPerSecond=HZ, enableGPUDynamics=False,
     broadphaseType='SAP',solverType='TGS',enableCCD=True, bounceThreshold=.06,
     enableStabilization=True,enableEnhancedDeterminism=True,frictionOffsetThreshold=.0006,frictionCorrelationDistance=.001)

def rigid(o, mass, inertia, center=(0,0,0), cue=False):
    p=o.GetPrim()
    api=Ph.RigidBodyAPI.Apply(p)
    api.CreateRigidBodyEnabledAttr(True)
    api.CreateKinematicEnabledAttr(cue)
    api.CreateVelocityAttr((0,0,0))
    api.CreateAngularVelocityAttr((0,0,0))
    a=Ph.MassAPI.Apply(p)
    a.CreateMassAttr(mass)
    a.CreateCenterOfMassAttr(center)
    a.CreateDiagonalInertiaAttr(inertia)
    a.CreatePrincipalAxesAttr(Gf.Quatf(1))
    phys(p,'RigidBody',enableCCD=not cue,disableGravity=cue, angularDamping=.68,
         linearDamping=0. if not cue else 18., solverPositionIterationCount=16,
         solverVelocityIterationCount=4,maxAngularVelocity=36000.,sleepThreshold=.0015,
         stabilizationThreshold=.00001 if cue else .013)
    o.AddOrientOp().Set(Gf.Quatf(1))

# Pair values are selected by max(friction) and min(restitution).
pairs={'Resin':(.07,.05,.95),'Cloth':(.24,.20,.55),'Rubber':(.24,.20,.85),
       'Leather':(.70,.60,.73),'Liner':(.55,.42,.12),'Frame':(.36,.30,.38)}
pm={}
for k,(mu,md,e) in pairs.items():
    m=pm[k]=Shade.Material.Define(S,P+'/'+k)
    api=Ph.MaterialAPI.Apply(m.GetPrim())
    api.CreateStaticFrictionAttr(mu)
    api.CreateDynamicFrictionAttr(md)
    api.CreateRestitutionAttr(e)
    phys(m.GetPrim(),'Material',frictionCombineMode='max',restitutionCombineMode='min')

def collision(o,key,hidden=False,hull=False):
    p=o.GetPrim()
    Ph.CollisionAPI.Apply(p).CreateCollisionEnabledAttr(True)
    phys(p,'Collision',contactOffset=.00025,restOffset=0.)
    if p.IsA(Geo.Mesh):
        Ph.MeshCollisionAPI.Apply(p).CreateApproximationAttr('convexHull' if hull else 'none')
    Shade.MaterialBindingAPI.Apply(p).Bind(pm[key],materialPurpose='physics')
    if hidden:
        o.CreateVisibilityAttr('invisible')
        o.CreatePurposeAttr('guide')
    return o

looks={}
def paint(key,hexcode,rough=.35,metal=0.):
    c=tuple((int(hexcode[j:j+2],16)/255.)**2.2 for j in (0,2,4))
    m=Shade.Material.Define(S,L+'/'+key)
    shd=Shade.Shader.Define(S,L+'/'+key+'/Surface')
    shd.CreateIdAttr('UsdPreviewSurface')
    for name,typ,val in [('diffuseColor',T.Color3f,c),('roughness',T.Float,rough),
                         ('metallic',T.Float,metal),('ior',T.Float,1.51)]:
        shd.CreateInput(name,typ).Set(val)
    m.CreateSurfaceOutput().ConnectToSource(shd.ConnectableAPI(),'surface')
    looks[key]=(m,c)
def bind(o,key):
    if key:
        m,c=looks[key]
        Shade.MaterialBindingAPI.Apply(o.GetPrim()).Bind(m)
        o.CreateDisplayColorAttr([c])
    return o
for k,c,r,m in [
 ('Felt','147242',.96,0),('RailFelt','0e6535',.93,0),('Mark','c4cace',.88,0),
 ('Jet','13161d',.32,.14),('Carbon','282d36',.26,.28),('Slate','333b45',.36,.36),
 ('Aluminum','abb3b9',.27,.86),('Brass','dfad60',.26,.74),('Leather','17171a',.69,0),
 ('Shadow','090a0f',.91,0),('Rosewood','653525',.28,0),('Maple','e8c28f',.33,0),
 ('Grip','312926',.65,0),('Chalk','5395be',.77,0),('Floor','252d39',.85,0)]:
    paint(k,c,r,m)
for i,c in enumerate(['fffaf1','ffbb06','1346b7','d91e24','ef549b','7226a3',
                       '008059','81321b','111218','ffbd05']):
    paint('Ball'+str(i),c,.145)
paint('Ink','08090c',.17)
paint('Ivory','fffdf3',.16)

def mesh(path,verts,faces,key,normals=None):
    v=np.asarray(verts,dtype=np.float32)
    o=Geo.Mesh.Define(S,path)
    o.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(v))
    o.CreateFaceVertexCountsAttr([len(f) for f in faces])
    o.CreateFaceVertexIndicesAttr([int(i) for f in faces for i in f])
    o.CreateSubdivisionSchemeAttr('none')
    o.CreateExtentAttr([tuple(v.min(0).tolist()),tuple(v.max(0).tolist())])
    if normals is not None:
        o.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(normals,dtype=np.float32)))
        o.SetNormalsInterpolation('vertex')
    return bind(o,key)

def solid(path,poly,lo,hi,key):
    # A single welded triangle mesh, including the concave lips of the slate.
    verts=[]; idx={}; faces=[]
    def add(x,y,z):
        pt=(round(x,8),round(y,8),round(z,8))
        if pt not in idx: idx[pt]=len(verts); verts.append(pt)
        return idx[pt]
    for pg in sh.get_parts(sh.orient_polygons(poly)):
        for tri in sh.constrained_delaunay_triangles(pg).geoms:
            pts=list(sh.orient_polygons(tri).exterior.coords)[:-1]
            faces.append([add(x,y,hi) for x,y in pts])
            if lo!=hi: faces.append([add(x,y,lo) for x,y in pts[::-1]])
        if lo!=hi:
            for ring in (pg.exterior,*pg.interiors):
                for a,b in zip(ring.coords,ring.coords[1:]):
                    faces.append([add(*a,lo),add(*b,lo),add(*b,hi),add(*a,hi)])
    return mesh(path,verts,faces,key)
def rect(x,y,w,h,r=0):
    p=sh.box(x-w/2+r,y-h/2+r,x+w/2-r,y+h/2-r)
    return p.buffer(r,quad_segs=12) if r else p
def roundbox(path,x,y,w,d,lo,hi,key,r=.01):
    return solid(path,rect(x,y,w,d,r),lo,hi,key)
def loft(path,levels,key):
    # Ordered horizontal rings from bottom to top, CCW from +Z.
    v=[]; f=[]; n=len(levels[0][0])
    for ring,z in levels:
        q=len(v)
        if q:
            for j in range(n):
                i=q+j; k=q+(j+1)%n
                f.append([i-n,k-n,k,i])
        v.extend([(x,y,z) for x,y in ring])
    f.extend([list(reversed(range(n))),list(range(len(v)-n,len(v)))])
    return mesh(path,v,f,key)
def pedestal(path,x,levels,key):
    return loft(path,[(list(sh.orient_polygons(rect(x,0,w,d,.038)).exterior.coords)[:-1],z)
                      for z,w,d in levels],key)
def textshape(s,height,spacing=0):
    font=FontProperties(family='DejaVu Sans',weight='bold')
    result=[]; left=0
    for c in s:
        if c==' ': left+=.42; continue
        pg=sh.Polygon()
        for p in TextPath((0,0),c,size=100,prop=font).to_polygons():
            pg=pg.symmetric_difference(sh.Polygon(p/100).buffer(0))
        a,b,cx,d=pg.bounds
        from shapely.affinity import translate,scale
        result.append(translate(pg,left-a,0))
        left+=cx-a+.08+spacing
    shape=sh.union_all(result)
    a,b,c,d=shape.bounds
    return scale(translate(shape,-(a+c)/2,-(b+d)/2),height/(d-b),height/(d-b),origin=(0,0))
def lettering(path,s,h,origin,u,v,key,spacing=0):
    pts=[]; fs=[]
    for tri in sh.constrained_delaunay_triangles(textshape(s,h,spacing)).geoms:
        fs.append(list(range(len(pts),len(pts)+3)))
        for x,y in list(sh.orient_polygons(tri).exterior.coords)[:-1]:
            pts.append(A(origin)+x*A(u)+y*A(v))
    mesh(path,pts,fs,key)
def ball_collider(path,xyz,r,key):
    o=Geo.Sphere.Define(S,path)
    o.CreateRadiusAttr(r)
    o.CreateExtentAttr([(-r,)*3,(r,)*3])
    if xyz: o.AddTranslateOp().Set(Gf.Vec3d(*xyz))
    return collision(o,key,True)

paint('Walnut','682818',.31)
paint('Cherry','8b3922',.29)
paint('Rose','59171b',.22)
paint('Piping','edb563',.21,.52)
paint('Hide','daa971',.56)
paint('Thread','ffeaca',.65)
paint('Braid','f3e6ca',.51)
paint('Wire','42312a',.31,.46)

def rods(path,lines,radius,key,n=7):
    verts=[];faces=[];normals=[]
    for pts in lines:
        pts=A(pts)
        for k,p in enumerate(pts):
            tangent=unit(pts[min(k+1,len(pts)-1)]-pts[max(0,k-1)])
            if k==0:
                ref=A([0.,0.,1.]) if abs(tangent[2])<.93 else A([0.,1.,0.])
            side=unit(np.cross(tangent,ref))
            ref=np.cross(side,tangent)
            q=len(verts)
            for i in range(n):
                v=cos(2*pi*i/n)*ref+sin(2*pi*i/n)*side
                verts.append(p+radius*v);normals.append(v)
                if k:
                    j=(i+1)%n
                    faces.append((q-n+i,q-n+j,q+j,q+i))
    return mesh(path,verts,faces,key,normals)

def fittings(path,x,y):
    sign=-1 if x>0 else 1
    # Turned leather collar with concentric piping and hand-stitch detail.
    axis=[0,0,1];origin=(x,y,Z)
    surface(path+'/Skirt',axis,[1,0,0],[(-.145,.059),(-.142,.071),(-.137,.074),(-.112,.076),(-.083,.092),(-.055,.093),(-.042,.077),(-.03,.074)],'Hide',80,origin,False)
    for k,(h,r) in enumerate([(-.14,.072),(-.126,.075),(-.057,.093)]):
        surface(path+f'/Band{k}',axis,[1,0,0],[(h-.002,r),(h,r+.002),(h+.002,r)],'Rose',72,origin,False)
    rods(path+'/Seams', [[(x+.094*cos(a+t),y+.094*sin(a+t),Z-.069) for t in (0,.063)] for a in np.arange(0,2*pi,.111)],.001,'Thread')
    # Opposite helical cords intersect at each diamond knot; leave an exit at the foot.
    strands=[]
    for hand in [-1,1]:
        for j in range(16):
            strand=[]
            for k in range(15):
                u=k/14
                a=j*pi/8+hand*u*pi*.85
                r=.065-.027*u+.005*sin(pi*u)
                if u>.72 and cos(a)*sign>.32:
                    if len(strand)>1:strands.append(strand)
                    strand=[]
                else:strand.append((x+r*cos(a),y+r*sin(a),Z-.132-.218*u))
            if len(strand)>1:strands.append(strand)
    rods(path+'/Net',strands,.0021,'Braid',6)
    for j,(u,r) in enumerate([(.0,.066),(.52,.056),(.99,.039)]):
        rods(path+f'/Knot{j}',[[(x+r*cos(t),y+r*sin(t),Z-.132-.218*u) for t in np.linspace(0,2*pi,48)]],.003,'Braid')
    # Hidden smooth collision skin avoids snagging the sphere on individual strands.
    ring=sh.Point(x,y).buffer(.061).difference(sh.Point(x,y).buffer(.058))
    collision(solid(path+'/Sleeve',ring,Z-.29,Z-.028,'Shadow'),'Liner',True)
    def rail(t,v,d):
        return (x+sign*t,y+v,Z-.298-.115*t+d)
    runners=[[rail(t,v,h) for t in (-.045,.854)] for v,h in [(-.016,-.048),(.016,-.048),(-.038,-.021),(.038,-.021)]]
    collision(rods(path+'/Tray',runners,.0045,'Wire',10),'Liner')
    hoops=[]
    for t in [-.045,.18,.45,.72,.854]:
        hoops.append([rail(t,.041*cos(a),-.014-.044*sin(a)) for a in np.linspace(0,pi,17)])
    rods(path+'/Hoops',hoops,.004,'Piping')
    collision(rods(path+'/Stops',[[rail(t,-.04,-.022),rail(t,.04,-.022)] for t in [-.045,.854]],.006,'Wire'),'Liner')
    rods(path+'/Suspension',[[rail(t,.038,-.018),rail(t,.038,.027),rail(t,0,.19+.115*t)] for t in [.18,.72]],.004,'Brass')

def joinery():
    for j,x in enumerate([-1.46,-.52,.52,1.46]):
        for k,y in enumerate([-.705,.705]):
            p=B+f'/Leg_{j}_{k}';xf(p)
            profile=[(0,.078),(.013,.093),(.029,.096),(.042,.093),(.06,.075),(.075,.066),(.085,.078),(.098,.081),(.106,.075),(.129,.073),(.31,.089),(.327,.10),(.341,.101),(.352,.087),(.37,.078),(.391,.088),(.412,.115),(.427,.122),(.445,.118),(.47,.089),(.482,.091),(.495,.117),(.51,.119),(.53,.104)]
            surface(p+'/Carving',[0,0,1],[1,0,0],profile,'Cherry',64,(x,y,0),False)
            rods(p+'/Flutes',[[(x+r*cos(a),y+r*sin(a),z) for z,r in [(.112,.074),(.128,.076),(.302,.091),(.32,.093)]] for a in np.arange(0,2*pi,.262)],.006,'Walnut')
            for i,(z,r) in enumerate([(.035,.095),(.095,.081),(.334,.101),(.425,.122),(.5,.12)]):
                surface(p+f'/Ring{i}',[0,0,1],[1,0,0],[(z-.004,r),(z,r+.002),(z+.004,r)],'Piping',64,(x,y,0),False)
            roundbox(p+'/Capital',x,y,.23,.23,.521,.647,'Walnut',.015)
            roundbox(p+'/Fillet',x,y,.235,.235,.539,.547,'Brass',.012)
    for k,side in enumerate([-1,1]):
        for face in [0,1]:
            def pos(t,w):return (side*(X+w),t) if face else (t,side*(Y+w))
            for j,t in enumerate(([-.56,.56] if face else [-1.4,-.42,.42,1.4])):
                a,b=pos(t,.147)
                roundbox(B+f'/Panel{k}_{face}_{j}',a,b,*((.012,.137) if face else (.137,.012)),Z-.158,Z-.04,'Rose',.003)
                for l,dt in enumerate([-.058,.058]):
                    u,v=pos(t+dt,.154)
                    roundbox(B+f'/Inlay{k}_{face}_{j}_{l}',u,v,.004,.004,Z-.154,Z-.044,'Piping',.001)

def table():
    pockets=[]
    for sy in (-1,1):
        for sx in (-1,0,1):
            pockets.append((sx*(X+.025),sy*(Y+(.025 if sx else .064))))
    def cuts(r):
        return sh.union_all([sh.Point(x,y).buffer(r,quad_segs=32) for x,y in pockets])
    slate=rect(0,0,2*(X+.05),2*(Y+.05)).difference(cuts(.058))
    collision(solid(B+'/Bed',slate,Z-.028,Z,'Felt'),'Cloth')
    base=rect(0,0,2*(X+.148),2*(Y+.148),.083)
    inner=rect(0,0,2*(X+.05),2*(Y+.05))
    rim=base.difference(inner)
    collision(solid(B+'/RailTop',rim.difference(cuts(.059)),Z-.027,Z+.044,'Rose'),'Frame')
    caps=sh.union_all([rect(x,y,.248 if x else .191,.248,.033) for x,y in pockets])
    pads=rim.intersection(caps).difference(cuts(.059))
    solid(B+'/PocketCaps',pads,Z+.0442,Z+.048,'Hide')
    for j,(x,y) in enumerate(pockets):
        p=sh.Point(x,y)
        for k,r in enumerate([.067,.081]):
            band=p.buffer(r+.0017,quad_segs=36).difference(p.buffer(r,quad_segs=36))
            solid(B+f'/Piping{j}_{k}',pads.intersection(band),Z+.048,Z+.0487,'Rose')
    
    solid(B+'/Lip',rim.difference(cuts(.059)).intersection(cuts(.066)),Z+.045,Z+.0458,'Jet')
    solid(B+'/EdgeLine',base.buffer(-.008).difference(base.buffer(-.0096)).difference(cuts(.069)),
          Z+.044,Z+.04415,'Brass')
    for name,low,high,inset,mat in [('UpperBead',-.036,-.027,.002,'Piping'),
            ('Skirt',-.161,-.036,.006,'Jet'),('Veneer',-.136,-.051,.005,'Walnut'),
            ('Gold',-.143,-.140,.005,'Brass'),('Undercut',-.184,-.161,.026,'Slate')]:
        poly=base.buffer(-inset).difference(sh.union_all([rect(x,y,.236,.365,.053) for x,y in pockets]))
        solid(B+'/'+name,poly,Z+low,Z+high,mat)
    # Shoulder trim and two flush fasteners at each end of the apron.
    for j,sign in enumerate([-1,1]):
        for i,x in enumerate([-1.17,1.17]):
            for k,z in enumerate([Z-.063,Z-.123]):
                surface(B+f'/Bolts/Fastener_{j}_{i}_{k}',[0,sign,0],[1,0,0],
                        [(0,.004),(.001,.0035),(.001,0)],'Aluminum',24,
                        (x,sign*(Y+.143),z),False)
    for j,(x,y) in enumerate(pockets):
        path=B+f'/Pockets/Pocket_{j+1}'
        xf(path)
        p=sh.Point(x,y)
        ring=p.buffer(.061,quad_segs=32).difference(p.buffer(.058,quad_segs=32))
        fittings(path,x,y)
        # Wrap the upper arc behind the mouth only.
        collision(solid(path+'/Facing',ring.intersection(rim),Z-.028,Z+.044,'Leather'),'Liner')
    for i,h in enumerate([-.129,-.151]):
        edge=base.buffer(-.004).difference(base.buffer(-.01)).difference(sh.union_all([rect(x,y,.236,.365,.053) for x,y in pockets]))
        solid(B+f'/Stringer{i}',edge,Z+h,Z+h+.003,'Piping')
    joinery()
    for side in (-1,1):
        lettering(B+f'/Badge_{side+1}','SNOOKER',.038,(-.87,side*(Y+.1452),Z-.09),
                  (-side,0,0),(0,0,1),'Brass',.22)
    baulk=-X+.737
    marks=[rect(baulk,0,.001,2*Y),sh.LineString([(baulk+.292*cos(a),.292*sin(a)) for a in np.linspace(pi/2,1.5*pi,120)]).buffer(.0005)]
    solid(B+'/BreakMarks',sh.union_all(marks),Z,Z+.000035,'Mark')
    # Face cuts measured at the nose: corner 142 degrees and side 104.
    for side in (-1,1):
        for seg in (-1,0,1):
            def ring(t,z):
                c=CORNER/sqrt(2)
                end=tan(radians(52))*t
                if seg:
                    a=SIDE/2-t*tan(radians(14)); b=X-c+end
                    pts=[(seg*u,side*(Y+w)) for u,w in
                         [(a,t),(b,t),(X-c+tan(radians(52))*.05,.05),
                          (SIDE/2-.05*tan(radians(14)),.05)]]
                else:
                    b=Y-c+end
                    pts=[(side*(X+w),u) for u,w in
                         [(-b,t),(b,t),(Y-c+tan(radians(52))*.05,.05),
                          (-Y+c-tan(radians(52))*.05,.05)]]
                return list(sh.orient_polygons(sh.Polygon(pts)).exterior.coords)[:-1],Z+z
            levels=[ring(.023,.003),ring(.00055,H-.002),ring(0,H),
                    ring(.0008,H+.0018),ring(.003,H+.003),ring(.04995,.044)]
            o=loft(B+f'/Cushions/Rail_{side+1}_{seg+1}',levels,'RailFelt')
            collision(o,'Rubber')
    for k,v in dict(playLength=2*X,playWidth=2*Y,bedHeight=Z,cornerMouth=CORNER,
                    sideMouth=SIDE,noseHeight=H).items():
        S.GetPrimAtPath(B).CreateAttribute('pool:'+k,T.Double).Set(v)

def unit(v):
    return A(v)/np.linalg.norm(v)
def surface(path,axis,transverse,profile,key,n=96,center=(0,0,0),smooth=True):
    # Revolve from lower pole to upper pole.
    a=unit(axis); b=unit(transverse); c=np.cross(a,b)
    pts=[]; fs=[]; ns=[]
    for i,(z,r) in enumerate(profile):
        dz,dr=A(profile[min(i+1,len(profile)-1)])-profile[max(i-1,0)]
        for j in range(n if r>1e-10 else 1):
            t=2*pi*j/n
            radial=cos(t)*b+sin(t)*c
            pts.append(center+z*a+r*radial)
            ns.append(unit(z*a+r*radial) if smooth else unit(dz*radial-dr*a))
        if i:
            end=len(pts)
            for j in range(n):
                k=(j+1)%n
                if r<=1e-10: fs.append([end-1-n+j,end-1-n+k,end-1])
                elif profile[i-1][1]<=1e-10: fs.append([end-n-1,end-n+k,end-n+j])
                else: fs.append([end-2*n+j,end-2*n+k,end-n+k,end-n+j])
    return mesh(path,pts,fs,key,ns)

def cap(path,axis,radius,mat):
    a=unit(axis); b=unit(np.cross([0,0,1] if abs(a[2])<.95 else [1,0,0],a))
    surface(path,a,b,[(sqrt((R+.000035)**2-r*r),r) for r in np.linspace(radius,0,10)],mat,64)

def number(path,i,a,b):
    cap(path+'/Medallion',a,.0123,'Ivory')
    v=np.cross(a,b)
    shape=textshape(str(i),.014)
    if i in [6,9]: shape=shape.union(rect(0,-.0085,.006,.001))
    tris=sh.constrained_delaunay_triangles(shape)
    points=[]; faces=[]; normals=[]
    # Subdivide before projection to keep the ink on the spherical surface.
    def patch(p,q,r):
        if max(np.linalg.norm(p-q),np.linalg.norm(q-r),np.linalg.norm(r-p))>.002:
            s,t,u=(p+q)/2,(q+r)/2,(r+p)/2
            patch(p,s,u); patch(s,q,t); patch(t,r,u); patch(s,t,u)
            return
        faces.append([len(points)+j for j in range(3)])
        for x,y in (p,q,r):
            vec=x*b+y*v+sqrt((R+.000095)**2-x*x-y*y)*a
            points.append(vec); normals.append(unit(vec))
    for tri in tris.geoms:
        patch(*A(sh.orient_polygons(tri).exterior.coords)[:3])
    mesh(path+'/Digit',points,faces,'Ink',normals)

def balls():
    import sys
    sys.path.insert(0,str(OUT/'web'))
    from rules import layout,K
    positions={i:(x/K,y/K,Z+R) for i,(x,y) in layout().items()}
    for i,c in enumerate(['fffefa']+['db1220']*15+['ffd028','138440','7d4421','1451d7','ff83a0','161119']):
        paint('Snooker'+str(i),c,.15)
    for i,center in positions.items():
        path=W+'/Balls/'+('CueBall' if i==0 else 'Ball_%02d'%i)
        o=xf(path,center)
        rigid(o,M,(.4*M*R*R,)*3)
        o.GetPrim().CreateAttribute('pool:number',T.Int).Set(i)
        ball_collider(path+'/Collision',None,R,'Resin')
        o=Geo.Sphere.Define(S,path+'/Surface')
        o.CreateRadiusAttr(R)
        bind(o,'Snooker'+str(i))
    return positions

def cue(positions):
    global direction
    path=W+'/Cue'
    d=A(positions[11])-positions[0]
    d[1]+=0
    d[2]=-.11*np.linalg.norm(d)
    direction=unit(d)
    o=xf(path,A(positions[0])-direction*(R+.03555))
    rigid(o,.54,(.000042,.087,.087),(-1.025,0,0),True)
    rot=Gf.Rotation(Gf.Vec3d(1,0,0),Gf.Vec3d(*direction))
    o.GetOrientOp().Set(Gf.Quatf(rot.GetQuat()))
    def lathe(name,p,key):
        return surface(path+'/'+name,[1,0,0],[0,1,0],list(reversed([(-x,r) for x,r in p])),
                       key,n=64,smooth=False)
    lathe('Tip',[(0,0),(.00035,.003),(.0017,.0062),(.004,.0063)],'Chalk')
    lathe('Pad',[(.004,.0063),(.007,.0063)],'Leather')
    lathe('Ferrule',[(.007,.0063),(.025,.0064)],'Ivory')
    lathe('Shaft',[(.025,.0064),(.32,.00675),(.74,.0107)],'Maple')
    lathe('Joint',[(.74,.0107),(.771,.011)],'Aluminum')
    lathe('Forearm',[(.771,.011),(1.015,.0135)],'Rosewood')
    lathe('Wrap',[(1.015,.0135),(1.335,.015)],'Grip')
    lathe('Sleeve',[(1.335,.015),(1.446,.0156)],'Jet')
    lathe('ButtCap',[(1.446,.0156),(1.463,.0156)],'Ivory')
    lathe('Bumper',[(1.463,.0156),(1.468,.014),(1.4732,.011),(1.4732,0)],'Leather')
    for i,(x,r) in enumerate([(.73,.0107),(.78,.0113),(.995,.0135),(1.007,.0136),
                               (1.34,.0151),(1.352,.0152),(1.434,.0157)]):
        lathe(f'Inlay_{i}',[(x,r+.0001),(x+.004,r+.0001)],'Brass')
    ball_collider(path+'/TipCollision',(-.0063,0,0),.0063,'Leather')
    for j,(x,r,y,t) in enumerate([(.007,.0063,.74,.0107),(.74,.0107,1.4732,.0156)]):
        c=lathe(f'BodyCollision_{j}',[(x,0),(x,r),(y,t),(y,0)],None)
        collision(c,'Frame',True,True)

def studio():
    collision(roundbox(W+'/Studio/Ground',0,0,30,30,-.1,0,'Floor'),'Frame')
    def aim(o,eye,target,up):
        mat=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*target),Gf.Vec3d(*up))
        o.AddTransformOp().Set(mat.GetInverse())
    for k,eye,target,f in [
        ('Overview',(3.2,-6.3,4.9),(-.24,0,.54),46),
        ('Overhead',(0,0,7.5),(0,0,Z),54),
        ('Rack',(.838,-.325,1.244),(.635,0,.786),60),
        ('Aim',(-2.74,-.42,1.21),(.35,-.03,.76),52)]:
        cam=Geo.Camera.Define(S,W+'/Views/'+k)
        aim(cam,eye,target,(0,1,0) if k=='Overhead' else (0,0,1))
        cam.CreateHorizontalApertureAttr(36.)
        cam.CreateVerticalApertureAttr(20.25)
        cam.CreateFocalLengthAttr(f)
        cam.CreateClippingRangeAttr((.01,100))
        cam.CreateFocusDistanceAttr(float(np.linalg.norm(A(eye)-target)))
    for key,eye,wh,color,power in [
         ('Softbox',(-.15,-.32,3.35),(3.1,1.1),(1,.968,.935),480),
         ('Edge',(.4,1.9,2.53),(3.2,.30),(.76,.87,1),550),
         ('Apron',(1.15,-3.45,1.25),(2.5,1.4),(.88,.92,1),180),
         ('Fill',(-2.8,-1.6,2.2),(1.7,.78),(1,.89,.75),320)]:
        ob=UsdLux.RectLight.Define(S,W+'/Studio/'+key)
        ob.CreateWidthAttr(wh[0]); ob.CreateHeightAttr(wh[1])
        ob.CreateIntensityAttr(power); ob.CreateColorAttr(color)
        aim(ob,eye,(0,0,.7),(0,1,0))
    sky=UsdLux.DomeLight.Define(S,W+'/Studio/Ambient')
    sky.CreateIntensityAttr(90)
    sky.CreateColorAttr((.83,.89,1))
    S.GetRootLayer().customLayerData={'cameraSettings':{'boundCamera':W+'/Views/Overview',
        'Perspective':{'position':Gf.Vec3d(3.2,-6.3,4.9),'target':Gf.Vec3d(-.24,0,.54)}}}

def main():
    table()
    cue(balls())
    studio()
    S.GetRootLayer().Export(str(OUT/'Snooker.usd'))
    stage=Usd.Stage.CreateInMemory()
    init(stage)
    stage.GetRootLayer().defaultPrim='World'
    p=stage.OverridePrim(W+'/Cue')
    p.CreateAttribute('physics:kinematicEnabled',T.Bool,False).Set(False)
    p.CreateAttribute('physics:velocity',T.Vector3f,False).Set(Gf.Vec3f(*map(float,7.2*direction)))
    p.CreateAttribute('physxRigidBody:enableCCD',T.Bool,False).Set(True)
    p.CreateAttribute('physxRigidBody:lockedRotAxis',T.Int,False).Set(7)
    stage.GetRootLayer().customLayerData=S.GetRootLayer().customLayerData
    layer=Sdf.Layer.CreateAnonymous()
    layer.TransferContent(stage.GetRootLayer())
    layer.subLayerPaths=['./Snooker.usd']
    layer.Export(str(OUT/'Break.usda'))
if __name__=='__main__': main()
