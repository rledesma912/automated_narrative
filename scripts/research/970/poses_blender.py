import bpy,sys,math
from mathutils import Vector as V
out,esc=sys.argv[-2],sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True); sc=bpy.context.scene
def mat(n,c,tr=0):
    m=bpy.data.materials.new(n); m.use_nodes=True; nt=m.node_tree; o=next(x for x in nt.nodes if x.type=='OUTPUT_MATERIAL'); b=nt.nodes.new('ShaderNodeBsdfDiffuse'); b.inputs[0].default_value=(*c,1); s=b.outputs[0]
    if tr:
        t=nt.nodes.new('ShaderNodeBsdfTranslucent'); t.inputs[0].default_value=(*c,1); x=nt.nodes.new('ShaderNodeMixShader'); x.inputs[0].default_value=tr; nt.links.new(s,x.inputs[1]); nt.links.new(t.outputs[0],x.inputs[2]); s=x.outputs[0]
    nt.links.new(s,o.inputs['Surface']); return m
def malla(n,v,e,f,m,suave=True):
    d=bpy.data.meshes.new(n); d.from_pydata(v,e,f); o=bpy.data.objects.new(n,d); sc.collection.objects.link(o); d.materials.append(m)
    if suave:
        for p in d.polygons: p.use_smooth=True
    return o
def piel(n,cadenas,m):
    """Un cuerpo de tubos: cada cadena es una lista de (x,y,z,radio)."""
    for k,c in enumerate(cadenas):
        cu=bpy.data.curves.new(f'{n}{k}','CURVE'); cu.dimensions='3D'; cu.bevel_depth=1; cu.bevel_resolution=5; cu.use_fill_caps=True; s=cu.splines.new('NURBS'); s.points.add(len(c)-1); s.order_u=3; s.use_endpoint_u=True
        for p,q in zip(s.points,c): p.co=(*q[:3],1); p.radius=q[3]
        o=bpy.data.objects.new(f'{n}{k}',cu); sc.collection.objects.link(o); cu.materials.append(m)
def bola(x,y,z,r,m,esc=(1,1,1)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r,location=(x,y,z),segments=32,ring_count=16); o=bpy.context.object; o.scale=esc; o.data.materials.append(m)
    for p in o.data.polygons: p.use_smooth=True
    return o
def luz(tipo,loc,e,mira,tam=1):
    d=bpy.data.lights.new('l',tipo); d.energy=e
    if tipo=='AREA': d.size=tam
    o=bpy.data.objects.new('l',d); o.location=loc; o.rotation_euler=(V(mira)-V(loc)).to_track_quat('-Z','Y').to_euler(); sc.collection.objects.link(o)
def mano(p,dedos,m,r=.03):
    bola(*p,.07,m,(1,.7,1)); piel('mano',[[(*p,r*1.3)]+[(*d,q) for d,q in zip(ds,(r,r*.8,.006))] for ds in dedos],m)
gris,claro,osc=mat('cuerpo',(.16,.16,.17)),mat('craneo',(.75,.72,.66)),mat('fondo',(.09,.09,.09)); C={}
if esc=='wendigo':
    tela=mat('tela',(.42,.46,.38),.5); H=2.3
    def hueco(z): return .25*math.exp(-((z-1.08)/.36)**2)+.02
    for s in (-1,1): # las dos hojas de la entrada, casi cerradas
        vs=[];fs=[];N,M=60,50
        for j in range(M+1):
            z=H*j/M; x0=s*max(.012,hueco(z)); x1=s*(2.3*(1-z/H)+.02)
            if abs(x1)<abs(x0): x1=x0+s*.01
            for i in range(N+1):
                u=i/N; x=x0+(x1-x0)*u; y=.05*math.sin(9*u+2*z)*(1-u)-.10*math.exp(-u*9)*(1 if .3<z<1.7 else .3); vs.append((x,y,z))
        for j in range(M):
            for i in range(N): a=j*(N+1)+i; fs.append((a,a+1,a+N+2,a+N+1))
        malla(f'hoja{s}',vs,[],fs,tela)
        malla(f'lado{s}',[(0,.0,H),(s*2.3,0,0),(s*2.3,-5,0),(0,-5,H)],[],[(0,1,2,3)],tela)
    # la cabeza entra; el cuerpo queda afuera, agachado
    piel('cr',[[(0,.10,1.18,.13),(0,-.08,1.17,.15),(0,-.26,1.07,.10),(0,-.46,.94,.065),(0,-.56,.88,.05)],[(0,-.06,1.05,.07),(0,-.28,.93,.045),(0,-.48,.82,.03)]],claro)
    for s in (-1,1):
        bola(s*.085,-.185,1.15,.04,osc)
        piel('asta',[[(s*.08,.02,1.28,.03),(s*.13,-.10,1.46,.028),(s*.20,-.16,1.62,.024),(s*.17,-.2,1.80,.012)],[(s*.13,-.10,1.46,.02),(s*.24,-.2,1.52,.016),(s*.30,-.26,1.62,.006)],[(s*.19,-.15,1.58,.018),(s*.10,-.22,1.68,.012),(s*.08,-.26,1.76,.005)]],claro)
    piel('cu',[[(0,.10,1.15,.12),(0,.45,1.32,.24),(.05,.85,1.45,.36),(.15,1.3,1.30,.34),(.25,1.7,.85,.26)],[(-.3,.6,1.35,.12),(-.62,.5,1.0,.08),(-.52,.14,.80,.06),(-.30,-.06,.84,.045)],[(.35,.6,1.35,.12),(.74,.5,.95,.08),(.55,.15,.62,.06),(.27,-.06,.72,.045)],[(.3,1.6,.85,.17),(.75,1.1,.75,.12),(.8,1.5,.1,.08)],[(-.1,1.6,.85,.17),(-.6,1.15,.7,.12),(-.6,1.5,.1,.08)]],gris)
    mano((-.27,-.12,.85),[[(-.33-.02*k,-.17,.93-.055*k),(-.42-.02*k,-.17,.95-.07*k),(-.54-.01*k,-.13,.93-.085*k)] for k in range(4)],gris,.022)
    mano((.25,-.12,.73),[[(.31+.02*k,-.17,.81-.055*k),(.40+.02*k,-.17,.83-.07*k),(.52+.01*k,-.13,.81-.085*k)] for k in range(4)],gris,.022)
    luz('AREA',(.6,6,3.2),900,(0,0,1),1.0); luz('AREA',(-1.2,-3,2.0),14,(0,-.2,1),1.5)
    C={'1_de_frente':((0,-3.5,1.05),(0,0,1.14),34),'2_desde_el_piso':((-.95,-2.7,.25),(.05,0,1.12),29),'3_muy_cerca':((.55,-2.35,1.15),(-.22,0,1.22),36)}
else:
    cor=mat('corteza',(.30,.27,.24))
    def tronco(x,y,r,h=7,seed=0):
        vs=[];N,M=64,40
        for j in range(M+1):
            z=h*j/M; q=r*(1+.55*math.exp(-z*2.6)-.03*z)
            for i in range(N): t=2*math.pi*i/N; k=q*(1+.035*math.sin(11*t+seed+.6*z)+.02*math.sin(23*t+z)); vs.append((x+k*math.cos(t)+.03*math.sin(z+seed),y+k*math.sin(t),z))
        malla('tronco',vs,[],[(j*N+i,j*N+(i+1)%N,(j+1)*N+(i+1)%N,(j+1)*N+i) for j in range(M) for i in range(N)],cor)
    tronco(0,0,.42); next(o for o in sc.objects if o.name.startswith('tronco')).is_holdout=True
    # todo del mismo lado: la cara, un hombro y las dos manos; el cuerpo, detras del tronco
    bola(.60,.10,1.98,.165,gris,(.88,.95,1.15)); piel('hoc',[[(.60,0,1.98,.06),(.60,-.12,1.93,.035),(.60,-.22,1.86,.008)],[(.51,.12,2.10,.045),(.47,.12,2.24,.03),(.45,.12,2.33,.004)],[(.69,.12,2.10,.045),(.73,.12,2.24,.03),(.75,.12,2.33,.004)]],gris)
    for s in (-1,1): bola(.60+s*.066,-.045,2.02,.034,claro)
    piel('boca',[[(.51,-.03,1.88,.012),(.60,-.07,1.845,.018),(.69,-.03,1.88,.012)]],claro)
    piel('cu',[[(.55,.2,1.88,.08),(.42,.4,1.7,.13),(.20,.62,1.4,.22),(.12,.66,1.0,.17),(.1,.65,.8,.16)],[(.42,.42,1.62,.12),(.72,.30,1.42,.075),(.70,-.12,1.36,.055),(.46,-.33,1.46,.04)],[(.16,.65,.85,.13),(.2,.55,.45,.09),(.15,.7,.05,.07)]],gris)
    for z in (1.47,): mano((.42,-.40,z),[[(.33,-.46,z+.09-.055*k),(.22,-.49,z+.10-.07*k),(.08,-.50,z+.09-.085*k)] for k in range(4)],gris,.02)
    luz('AREA',(3,7,5),700,(0,0,1.5),3); luz('AREA',(2.2,-4,3.2),120,(.4,0,1.7),1.5)
    C={'cerca':((.75,-2.5,1.75),(.22,0,1.80),36)}
w=bpy.data.worlds.new('w'); sc.world=w; w.use_nodes=True; next(n for n in w.node_tree.nodes if n.type=='BACKGROUND').inputs[0].default_value=(.02,.024,.03,1)
sc.render.film_transparent=True; sc.render.image_settings.color_mode='RGBA'; sc.render.engine='CYCLES'; sc.cycles.samples=40; sc.cycles.use_denoising=True; sc.render.resolution_x,sc.render.resolution_y=1280,720; sc.view_settings.exposure=.6
p=bpy.context.preferences.addons['cycles'].preferences
try:
    p.compute_device_type='CUDA'; p.get_devices(); [setattr(d,'use',True) for d in p.devices]; sc.cycles.device='GPU'
except Exception as e: print('CPU',e)
for n,(l,m,f) in C.items():
    cd=bpy.data.cameras.new(n); cd.lens=f; o=bpy.data.objects.new(n,cd); o.location=l; o.rotation_euler=(V(m)-V(l)).to_track_quat('-Z','Y').to_euler(); sc.collection.objects.link(o); sc.camera=o; sc.render.filepath=f'{out}/{esc}_{n}.png'; bpy.ops.render.render(write_still=True)

