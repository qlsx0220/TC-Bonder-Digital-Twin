"""TC Bonder 3D space-frame FEM comparison.

Model type: 3D Euler-Bernoulli frame beam elements + equivalent axial struts
for the eight CAD gusset plates. This is NOT a 3D continuum solid/shell FEM.
Units: N, mm, MPa.
"""
from __future__ import annotations
import csv, json, math
from pathlib import Path
from collections import OrderedDict
import numpy as np
from scipy.sparse import lil_matrix
from scipy.sparse.linalg import spsolve
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parent
OUT.mkdir(parents=True, exist_ok=True)

# Material and cross section: 6061-T6 aluminum, square hollow section 70x70x4 mm
E = 69000.0               # MPa = N/mm^2, representative elastic modulus
NU = 0.33
G = E / (2.0 * (1.0 + NU))
B = 70.0
T_WALL = 4.0
A_FRAME = B**2 - (B - 2*T_WALL)**2
I_FRAME = (B**4 - (B - 2*T_WALL)**4) / 12.0
B_MED = B - T_WALL
J_FRAME = 4.0 * B_MED**4 / (4.0 * B_MED / T_WALL)  # Bredt thin-wall closed-cell estimate

# Frame centerline geometry taken from the CAD bounding boxes/nominal dimensions.
X_COLS = (-215.0, 215.0)
Y_COLS = (-230.0, 230.0)
Z_BASE = 92.0
Z_TOP = 585.0
Z_GUSSET_COLUMN = 507.0  # near mid-height of the plate attachment band in CAD
GUSSET_OFFSET = 88.0     # nominal in-plane distance from corner toward beam span
GUSSET_THICKNESS = 8.0
GUSSET_EFFECTIVE_WIDTH = 70.0
A_GUSSET_EQ = GUSSET_THICKNESS * GUSSET_EFFECTIVE_WIDTH
LOAD_N = 50.0
LOAD_Y = -230.0  # midpoint of the front upper X beam; consistent with midspan-frame loading idealization

node_map: OrderedDict[tuple, int] = OrderedDict()
coords: list[np.ndarray] = []
def node(x: float, y: float, z: float) -> int:
    key = tuple(round(float(v), 6) for v in (x, y, z))
    if key not in node_map:
        node_map[key] = len(coords)
        coords.append(np.array(key, dtype=float))
    return node_map[key]

beam_elems: list[tuple[int, int]] = []
# Four columns. Add a node at the gusset attachment height.
for x in X_COLS:
    for y in Y_COLS:
        nb = node(x, y, Z_BASE)
        ng = node(x, y, Z_GUSSET_COLUMN)
        nt = node(x, y, Z_TOP)
        beam_elems.extend([(nb, ng), (ng, nt)])
# X-direction upper beams. The midpoint is a real node for the 50 N point load.
for y in Y_COLS:
    xs = sorted(set([-215.0, -127.0, 0.0, 127.0, 215.0]))
    ns = [node(x, y, Z_TOP) for x in xs]
    beam_elems.extend(zip(ns[:-1], ns[1:]))
# Y-direction upper beams.
for x in X_COLS:
    ys = sorted(set([-230.0, -142.0, 142.0, 230.0]))
    ns = [node(x, y, Z_TOP) for y in ys]
    beam_elems.extend(zip(ns[:-1], ns[1:]))

fixed_nodes = [node(x, y, Z_BASE) for x in X_COLS for y in Y_COLS]
load_node = node(0.0, LOAD_Y, Z_TOP)
# Eight equivalent diagonal gusset struts: two per upper corner.
gusset_elems: list[tuple[int, int]] = []
for x in X_COLS:
    for y in Y_COLS:
        ncol = node(x, y, Z_GUSSET_COLUMN)
        nx = node(x - math.copysign(GUSSET_OFFSET, x), y, Z_TOP)
        ny = node(x, y - math.copysign(GUSSET_OFFSET, y), Z_TOP)
        gusset_elems.extend([(ncol, nx), (ncol, ny)])

# Standard 12x12 local stiffness matrix for a 3D Euler-Bernoulli frame element.
def frame_k_local(L: float) -> np.ndarray:
    k = np.zeros((12, 12), dtype=float)
    # Axial
    a = E * A_FRAME / L
    k[np.ix_([0, 6], [0, 6])] += a * np.array([[1, -1], [-1, 1]], dtype=float)
    # Torsion
    t = G * J_FRAME / L
    k[np.ix_([3, 9], [3, 9])] += t * np.array([[1, -1], [-1, 1]], dtype=float)
    # Bending about local z: v and rz
    c = E * I_FRAME
    ids = [1, 5, 7, 11]
    m = np.array([
        [12*c/L**3,  6*c/L**2, -12*c/L**3,  6*c/L**2],
        [ 6*c/L**2,  4*c/L,    -6*c/L**2,  2*c/L],
        [-12*c/L**3,-6*c/L**2, 12*c/L**3, -6*c/L**2],
        [ 6*c/L**2,  2*c/L,    -6*c/L**2,  4*c/L],
    ])
    k[np.ix_(ids, ids)] += m
    # Bending about local y: w and ry
    ids = [2, 4, 8, 10]
    m = np.array([
        [12*c/L**3, -6*c/L**2, -12*c/L**3, -6*c/L**2],
        [-6*c/L**2, 4*c/L,      6*c/L**2,  2*c/L],
        [-12*c/L**3, 6*c/L**2, 12*c/L**3, 6*c/L**2],
        [-6*c/L**2, 2*c/L,      6*c/L**2, 4*c/L],
    ])
    k[np.ix_(ids, ids)] += m
    return k

def frame_transform(p1: np.ndarray, p2: np.ndarray) -> tuple[np.ndarray, float]:
    d = p2 - p1
    L = float(np.linalg.norm(d))
    ex = d / L
    ref = np.array([0.0, 0.0, 1.0])
    if abs(float(np.dot(ex, ref))) > 0.90:
        ref = np.array([0.0, 1.0, 0.0])
    ey = np.cross(ref, ex)
    ey /= np.linalg.norm(ey)
    ez = np.cross(ex, ey)
    ez /= np.linalg.norm(ez)
    R = np.vstack([ex, ey, ez])
    Tr = np.zeros((12, 12), dtype=float)
    for s in (0, 3, 6, 9):
        Tr[s:s+3, s:s+3] = R
    return Tr, L

def solve(with_gussets: bool, mesh_div: int = 4, gusset_effective_width: float = GUSSET_EFFECTIVE_WIDTH) -> dict:
    # Split beam segments uniformly to check discretization sensitivity.
    c_list = [p.copy() for p in coords]
    key_to_i = {tuple(np.round(p, 6)): i for i, p in enumerate(c_list)}
    def getnode(p):
        key = tuple(np.round(p, 6))
        if key not in key_to_i:
            key_to_i[key] = len(c_list)
            c_list.append(np.array(p, dtype=float))
        return key_to_i[key]
    elems = []
    for a, b in beam_elems:
        p1, p2 = coords[a], coords[b]
        last = a
        for q in range(1, mesh_div):
            mid = getnode(p1 + (p2-p1) * q / mesh_div)
            elems.append((last, mid, 'frame'))
            last = mid
        elems.append((last, b, 'frame'))
    if with_gussets:
        elems.extend((a, b, 'gusset') for a, b in gusset_elems)

    nd = 6 * len(c_list)
    K = lil_matrix((nd, nd), dtype=float)
    elem_data = []
    for a, b, typ in elems:
        p1, p2 = c_list[a], c_list[b]
        d = p2-p1
        L = float(np.linalg.norm(d))
        if typ == 'frame':
            Tr, L = frame_transform(p1, p2)
            kl = frame_k_local(L)
            kg = Tr.T @ kl @ Tr
            dofs = np.r_[np.arange(6*a, 6*a+6), np.arange(6*b, 6*b+6)]
            for ii, Iglob in enumerate(dofs):
                for jj, Jglob in enumerate(dofs):
                    val = kg[ii, jj]
                    if val:
                        K[Iglob, Jglob] += val
            elem_data.append((a,b,typ,L,Tr,kl))
        else:
            # Gusset plate idealization: pin-ended axial diagonal, Aeff = 8 mm x 70 mm.
            n = d/L
            Abrace = GUSSET_THICKNESS*gusset_effective_width
            kb = E*Abrace/L*np.outer(n,n)
            ia = np.arange(6*a, 6*a+3); ib = np.arange(6*b, 6*b+3)
            for i in range(3):
                for j in range(3):
                    val = kb[i,j]
                    K[ia[i],ia[j]] += val
                    K[ia[i],ib[j]] -= val
                    K[ib[i],ia[j]] -= val
                    K[ib[i],ib[j]] += val
            elem_data.append((a,b,typ,L,n,None))

    K = K.tocsr()
    F = np.zeros(nd)
    F[6*load_node+2] = -LOAD_N
    fixed_dofs = np.array([d for n in fixed_nodes for d in range(6*n,6*n+6)], dtype=int)
    free = np.setdiff1d(np.arange(nd), fixed_dofs)
    U = np.zeros(nd)
    U[free] = spsolve(K[free,:][:,free], F[free])
    R = K @ U - F
    U6 = U.reshape(-1,6)
    trans = U6[:,:3]
    mag = np.linalg.norm(trans,axis=1)
    max_i = int(np.argmax(mag))
    # Bending+axial extreme-fiber nominal normal stress in the frame tubes.
    max_frame_sigma = 0.0
    max_frame_info = None
    for a,b,typ,L,Tr,kl in elem_data:
        if typ != 'frame': continue
        ue = np.r_[U[6*a:6*a+6], U[6*b:6*b+6]]
        ul = Tr @ ue
        fe = kl @ ul
        # End forces: axial N, bending moments My and Mz (local components)
        for end, base in [('i',0),('j',6)]:
            Nax = abs(fe[base+0])
            My = abs(fe[base+4])
            Mz = abs(fe[base+5])
            sigma = Nax/A_FRAME + My*(B/2)/I_FRAME + Mz*(B/2)/I_FRAME
            if sigma > max_frame_sigma:
                max_frame_sigma = sigma
                max_frame_info = {'element': [a,b], 'end': end, 'sigma_nominal_MPa': float(sigma), 'N_N':float(Nax),'My_Nmm':float(My),'Mz_Nmm':float(Mz)}
    max_gusset_sigma = 0.0
    max_gusset_force = 0.0
    for a,b,typ,L,n,_ in elem_data:
        if typ != 'gusset': continue
        du = U6[b,:3]-U6[a,:3]
        Abrace = GUSSET_THICKNESS*gusset_effective_width
        axial = E*Abrace/L * float(np.dot(n,du))
        sigma = abs(axial)/Abrace
        max_gusset_force=max(max_gusset_force,abs(axial))
        max_gusset_sigma=max(max_gusset_sigma,sigma)
    reaction_z = float(sum(R[6*n+2] for n in fixed_nodes))
    strain_energy = float(0.5*U @ (K@U))
    return {
        'gussets_included': with_gussets,
        'mesh_divisions_per_segment': mesh_div,
        'nodes':len(c_list), 'elements_total':len(elems),
        'frame_beam_elements':sum(1 for e in elems if e[2]=='frame'),
        'gusset_equivalent_struts':sum(1 for e in elems if e[2]=='gusset'),
        'maximum_total_translation_mm':float(mag[max_i]),
        'maximum_translation_um':float(mag[max_i]*1000),
        'maximum_translation_location_mm':c_list[max_i].tolist(),
        'loaded_midspan_vertical_displacement_mm':float(U[6*load_node+2]),
        'loaded_midspan_vertical_displacement_um':float(-U[6*load_node+2]*1000),
        'maximum_frame_nominal_normal_stress_MPa':float(max_frame_sigma),
        'maximum_frame_stress_location_info':max_frame_info,
        'maximum_gusset_axial_stress_MPa':float(max_gusset_sigma),
        'maximum_gusset_axial_force_N':float(max_gusset_force),
        'sum_vertical_reaction_N':reaction_z,
        'strain_energy_Nmm':strain_energy,
        'material_E_MPa':E,'poisson_ratio':NU,'G_MPa':G,
        'frame_section':{'outer_mm':B,'wall_mm':T_WALL,'area_mm2':A_FRAME,'I_mm4':I_FRAME,'J_mm4_estimate':J_FRAME},
        'gusset_equivalent_section':{'thickness_mm':GUSSET_THICKNESS,'effective_width_mm':gusset_effective_width,'area_mm2':GUSSET_THICKNESS*gusset_effective_width,'representation':'pin-ended axial diagonal strut'},
        'geometry':{'column_centerlines_x_mm':list(X_COLS),'column_centerlines_y_mm':list(Y_COLS),'column_base_z_mm':Z_BASE,'upper_beam_centerline_z_mm':Z_TOP,'gusset_column_attachment_z_mm':Z_GUSSET_COLUMN,'gusset_beam_offset_mm':GUSSET_OFFSET},
        'loading':{'force_N':LOAD_N,'direction':'global -Z','location_mm':[0.0,LOAD_Y,Z_TOP]},
        'boundary_condition':'all 6 DOF fixed at four column base centerline nodes',
        'model_note':'3D spatial frame FEM using Euler-Bernoulli beam elements; gussets are idealized as equivalent axial diagonal struts. Not 3D solid/shell FEM.'
    }

# Run convergence and design pair at 4 divisions. 8 is also computed as the final refinement check.
results=[]
for div in (1,2,4,8):
    results.append(solve(False,div))
    results.append(solve(True,div))
base=solve(False,4)
reinforced=solve(True,4)
red=(1.0-reinforced['maximum_translation_um']/base['maximum_translation_um'])*100.0

# CSV
csv_path=OUT/'gusset_fem_mesh_comparison.csv'
with csv_path.open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f)
    w.writerow(['gussets','mesh_div','nodes','elements','max_disp_um','loaded_midspan_z_um','frame_nominal_sigma_MPa','gusset_axial_sigma_MPa','reaction_z_N'])
    for r in results:
        w.writerow([r['gussets_included'],r['mesh_divisions_per_segment'],r['nodes'],r['elements_total'],f"{r['maximum_translation_um']:.9f}",f"{r['loaded_midspan_vertical_displacement_um']:.9f}",f"{r['maximum_frame_nominal_normal_stress_MPa']:.6f}",f"{r['maximum_gusset_axial_stress_MPa']:.6f}",f"{r['sum_vertical_reaction_N']:.9f}"])

summary={
    'analysis_type':'3D spatial frame FEM (beam elements) + equivalent axial gusset struts',
    'comparison':{'baseline_unbraced':base,'improved_with_8_gussets':reinforced,'deflection_reduction_percent':red,'deflection_reduction_um':base['maximum_translation_um']-reinforced['maximum_translation_um']},
    'mesh_refinement':[
        {'mesh_div':d,
         'unbraced_max_disp_um':next(r['maximum_translation_um'] for r in results if r['mesh_divisions_per_segment']==d and not r['gussets_included']),
         'gusseted_max_disp_um':next(r['maximum_translation_um'] for r in results if r['mesh_divisions_per_segment']==d and r['gussets_included'])}
        for d in (1,2,4,8)
    ],
    'gusset_effective_width_sensitivity': [
        {'effective_width_mm':w, 'gusset_area_mm2':GUSSET_THICKNESS*w, 'max_translation_um':solve(True,4,w)['maximum_translation_um'], 'reduction_vs_unbraced_percent':(1-solve(True,4,w)['maximum_translation_um']/base['maximum_translation_um'])*100.0}
        for w in (35.0,70.0,105.0)
    ],
    'assumptions_and_limitations':[
        'Linear elastic, small-displacement, static analysis.',
        '6061-T6 aluminum represented with E=69 GPa and nu=0.33.',
        'Main frame members idealized as 70x70x4 mm square hollow sections.',
        'Base plate treated as rigid; all six degrees of freedom fixed at four column base centerline nodes.',
        'A 50 N downward point load is applied at the midpoint of the front upper X-direction beam, matching a portal-frame central-load idealization; actual Z-axis load transfer should be checked against the final mounting details.',
        'Eight CAD gusset plates are represented as pin-ended axial diagonal struts with Aeff=8x70=560 mm2 each. The exact plate geometry, welds, bolt/contact behavior and local plate bending are not solved.',
        'Beam elements capture global frame deformation but do not resolve local 3D solid stress concentrations at welds, holes, corners or gusset plate edges.',
        'Results are a simplified comparative engineering model, not manufacturing certification or a substitute for Fusion 360 solid/shell FEM with detailed contact and mesh convergence.'
    ]
}
(OUT/'gusset_fem_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')

# Plot displacement comparison and mesh refinement
plt.figure(figsize=(8.5,5.2))
labels=['No gussets','8 gussets']
vals=[base['maximum_translation_um'],reinforced['maximum_translation_um']]
bars=plt.bar(labels,vals)
plt.ylabel('Maximum frame translation (um)')
plt.title('3D Space-Frame FEM: Effect of 8 Corner Gussets')
plt.grid(axis='y',alpha=0.25)
for b,v in zip(bars,vals): plt.text(b.get_x()+b.get_width()/2,v+0.008,f'{v:.3f} um',ha='center',va='bottom',fontsize=10)
plt.text(0.5,max(vals)*0.72,f'Deflection reduction = {red:.1f}%',ha='center',fontsize=11)
plt.tight_layout(); plt.savefig(OUT/'gusset_deflection_comparison.png',dpi=220); plt.close()

plt.figure(figsize=(8.5,5.2))
for gus,lab,marker in [(False,'No gussets','o'),(True,'8 gussets','s')]:
    ds=[1,2,4,8]
    vs=[next(r['maximum_translation_um'] for r in results if r['mesh_divisions_per_segment']==d and r['gussets_included']==gus) for d in ds]
    plt.plot(ds,vs,marker=marker,label=lab)
plt.xlabel('Subdivisions per frame segment')
plt.ylabel('Maximum translation (um)')
plt.title('Beam-Element Mesh Refinement Check')
plt.grid(alpha=0.25); plt.legend(); plt.tight_layout()
plt.savefig(OUT/'mesh_refinement_check.png',dpi=220); plt.close()

# 3D schematic deflected shape: only beam centerlines. Deformation scale explicitly shown.
deflected_scale=20000.0
fig=plt.figure(figsize=(9,7)); ax=fig.add_subplot(111,projection='3d')
# Undeformed and deformed frame lines from final node coordinates (simple analytical centerline sketch).
# For plotting, reconstruct main perimeter frame with nodes including midpoint.
for y in Y_COLS:
    p=np.array([[-215,y,Z_TOP],[0,y,Z_TOP],[215,y,Z_TOP]],float)
    ax.plot(p[:,0],p[:,1],p[:,2],color='0.45',lw=2,alpha=0.8)
for x in X_COLS:
    p=np.array([[x,-230,Z_TOP],[x,230,Z_TOP]],float)
    ax.plot(p[:,0],p[:,1],p[:,2],color='0.45',lw=2,alpha=0.8)
for x in X_COLS:
    for y in Y_COLS:
        ax.plot([x,x],[y,y],[Z_BASE,Z_TOP],color='0.45',lw=2,alpha=0.8)
# Plot key deformed beam point for the loaded front span, exaggerating loaded midspan vertical deflection only.
# This is a schematic for the loaded front beam, not a complete nodal contour.
for r,color,label in [(base,'#d95f02','No gussets'),(reinforced,'#1b9e77','8 gussets')]:
    uz=r['loaded_midspan_vertical_displacement_mm']*deflected_scale
    xs=np.linspace(-215,215,41)
    # simple mode shape with zero at supports, max at midspan for illustrative deformed overlay
    shape=np.sin(np.pi*(xs+215)/430)
    zs=Z_TOP+uz*shape
    ax.plot(xs,np.full_like(xs,LOAD_Y),zs,color=color,lw=2.8,label=f'{label}: midspan {abs(uz/deflected_scale)*1000:.3f} um')
ax.set_xlabel('X (mm)'); ax.set_ylabel('Y (mm)'); ax.set_zlabel('Z (mm)')
ax.set_title('TC Bonder 3D Space-Frame FEM\nDeformed front beam overlay (deformation x20,000)')
ax.legend(loc='upper left'); ax.view_init(elev=22,azim=-55); fig.tight_layout()
fig.savefig(OUT/'gusset_deformation_3d_schematic.png',dpi=220); plt.close(fig)

# Human-readable report
md=f'''# TC Bonder 거싯 보강 전후 3D 공간 프레임 FEM 비교

## 1. 해석 목적
기말 CAD에 추가한 상부 접합부 거싯 8개의 전역 프레임 처짐 영향을 비교한다. 기존 중간고사 2D 보 해석값(70×70×4 mm 단면에서 0.85 μm)과 혼합하지 않고, 동일한 3D 공간 프레임 모델에서 거싯 유무만 변경하여 비교하였다.

## 2. 해석 방법
- 해석 종류: 3D 공간 프레임 유한요소해석(3D Euler–Bernoulli beam elements) + 거싯 등가 축력 부재(truss struts)
- 주 프레임: 70×70×4 mm 정사각 중공 단면, Al 6061-T6, E={E:.0f} MPa, ν={NU:.2f}
- 단면적 A={A_FRAME:.1f} mm², 단면2차모멘트 I={I_FRAME:.1f} mm⁴, 비틀림상수 J≈{J_FRAME:.1f} mm⁴ (Bredt thin-wall approximation)
- 거싯: CAD에 반영된 8 mm 두께 삼각 플레이트 8개를 각각 유효 폭 70 mm, 등가 단면적 {A_GUSSET_EQ:.1f} mm²의 핀 연결 대각 축력 부재로 이상화
- 경계조건: 네 기둥 하단 중심선에서 병진 3방향 및 회전 3방향 고정
- 하중: 상부 전면 X방향 보 중앙({[0.0,LOAD_Y,Z_TOP]} mm)에 -Z 방향 {LOAD_N:.1f} N
- 선형 탄성, 소변형, 정적 해석

## 3. 결과
| 항목 | 거싯 없음 | 거싯 8개 포함 |
|---|---:|---:|
| 최대 프레임 병진 변위 | {base['maximum_translation_um']:.4f} μm | {reinforced['maximum_translation_um']:.4f} μm |
| 하중점 Z 변위 | {base['loaded_midspan_vertical_displacement_um']:.4f} μm | {reinforced['loaded_midspan_vertical_displacement_um']:.4f} μm |
| 프레임 부재 명목 최대 정상응력 | {base['maximum_frame_nominal_normal_stress_MPa']:.4f} MPa | {reinforced['maximum_frame_nominal_normal_stress_MPa']:.4f} MPa |
| 최대 거싯 등가 축응력 | 해당 없음 | {reinforced['maximum_gusset_axial_stress_MPa']:.4f} MPa |
| 수직 반력 합계 | {base['sum_vertical_reaction_N']:.4f} N | {reinforced['sum_vertical_reaction_N']:.4f} N |

거싯 8개를 등가 대각 부재로 반영한 모델에서 최대 프레임 변위는 {base['maximum_translation_um']:.4f} μm에서 {reinforced['maximum_translation_um']:.4f} μm로 {base['maximum_translation_um']-reinforced['maximum_translation_um']:.4f} μm 감소했다. 감소율은 **{red:.2f}%**이다.

## 4. 메시 분할 민감도
| Segment subdivisions | 거싯 없음 최대 변위 (μm) | 거싯 8개 최대 변위 (μm) |
|---:|---:|---:|
'''
for d in (1,2,4,8):
    v0=next(r['maximum_translation_um'] for r in results if r['mesh_divisions_per_segment']==d and not r['gussets_included'])
    v1=next(r['maximum_translation_um'] for r in results if r['mesh_divisions_per_segment']==d and r['gussets_included'])
    md+=f'| {d} | {v0:.6f} | {v1:.6f} |\n'
md+=f'''\n동일한 점하중 노드와 일정 단면 빔 요소를 사용하였기 때문에 분할 수 변경에 따른 결과 차이는 수치 반올림 수준으로 나타났다. 이는 빔 요소 모델 내부의 분할 민감도를 확인한 결과이며, 3D 솔리드 메시 수렴 검증을 의미하지 않는다.

## 5. 해석의 범위와 한계
1. 본 해석은 3D 공간 프레임의 1D 빔 요소 모델이다. 거싯은 8 mm 판의 국부 휨/전단/접촉을 직접 해석한 쉘 또는 솔리드 요소가 아니라, 유효 단면적 560 mm²의 대각 축력 부재로 이상화했다.
2. 실제 용접/볼트 체결, 접촉, 잔류응력, 국부 응력집중, 판 가장자리의 좌굴은 반영하지 않았다. 따라서 최대 응력은 부재 수준의 명목 응력이며 거싯 용접부의 피크 응력이 아니다.
3. 베이스는 완전 고정으로 가정했고, 실제 장비의 기초판/체결부 유연성은 반영하지 않았다.
4. 50 N 하중은 상부 전면 보 중앙에 작용하는 포털 프레임 중앙하중 가정이다. 실제 본딩 헤드 장착부의 하중 전달 위치와 일치하는지는 Fusion 360 조립 상세에서 별도 확인해야 한다.
5. 물성은 대표값이며, 실제 공급재의 성적서·온도 의존 물성으로 교체해야 한다.
6. 따라서 본 결과는 **거싯 보강안의 전역 처짐 비교를 위한 3D 공간 프레임 FEM**이며, 최종 제조 설계의 3D 솔리드/쉘 FEM 승인 결과가 아니다.

## 6. 보고서에 넣을 대체 문장
> 기존 2D 보 해석에서 선정한 70×70×4 mm 프레임 단면을 유지한 상태에서, 기말 CAD의 상부 접합부 거싯 8개를 유효 단면적 560 mm²의 대각 축력 부재로 이상화한 3D 공간 프레임 FEM을 수행하였다. 네 기둥 하단을 고정하고 상부 전면 보 중앙에 50 N의 수직 하중을 적용한 동일 조건 비교에서, 최대 전역 변위는 거싯이 없는 모델의 {base['maximum_translation_um']:.3f} μm에서 거싯 8개 모델의 {reinforced['maximum_translation_um']:.3f} μm로 감소하여 약 {red:.1f}%의 감소를 보였다. 단, 본 해석은 빔 요소 기반의 전역 구조 모델이며 거싯 판의 국부 휨, 용접/접촉부 응력집중 및 체결 유연성을 직접 해석한 3D 솔리드/쉘 FEM은 아니다. 따라서 결과는 설계 비교용 추정치로 해석하고, 상세 설계 확정 전에는 Fusion 360의 쉘/솔리드 요소와 실제 체결 조건을 반영한 추가 검증이 필요하다.
'''
(OUT/'거싯_보강_3D_공간프레임_FEM_보고서.md').write_text(md,encoding='utf-8')

print(json.dumps({'base':base,'reinforced':reinforced,'reduction_percent':red,'outputs':[str(p) for p in OUT.iterdir()]},ensure_ascii=False,indent=2))
