#!/usr/bin/env python3
"""Generate, execute and analyse native DUST wind-farm cases (stdlib only)."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import time
import hashlib
import re
import resource
import signal

ROOT = Path(__file__).resolve().parents[1]

def vector(values):
    return '(/' + ', '.join(f'{v:.10g}' for v in values) + '/)'

def layout(c, kind):
    if kind == 'isolated':
        return [("T01", 0, 0, 0., 0., c['hub_height_m'])]
    d = c['diameter_m']
    return [(f'T{r*c["columns"]+k+1:02d}', r, k,
             r*c['spacing_x_D']*d,
             (k-(c['columns']-1)/2 + (0.5*(r%2) if kind == 'staggered' else 0))*c['spacing_y_D']*d,
             c['hub_height_m']) for r in range(c['rows']) for k in range(c['columns'])]

def generate(a):
    c = json.loads((ROOT/'configs/study.json').read_text())
    p = c['profiles'][a.profile]
    points = layout(c, a.layout)
    dest = ROOT/'runs'/(getattr(a,'name',None) or f'{a.layout}-{a.profile}')
    if (dest/'Output').exists() and any((dest/'Output').iterdir()):
        raise SystemExit('Il caso contiene risultati: usa un nuovo profilo o archivia prima la cartella.')
    for folder in ('Output', 'Postpro', 'logs'):
        (dest/folder).mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT/'assets/naca0012.c81', dest/'naca0012.c81')
    radius = c['diameter_m']/2
    omega = c['tip_speed_ratio']*c['wind_speed_m_s']/radius
    dt = 2*math.pi/omega/p['steps_per_turn']
    steps = p.get('steps', math.ceil(p.get('duration_s', 0)/dt))
    wake_stride=p.get('wake_update_stride',1)
    particle_upper_bound = len(points)*c['blades']*4*p['elements_per_region']*math.ceil(steps/wake_stride)
    particle_capacity = max(p['particles'], math.ceil(1.1*particle_upper_bound))
    # Twist is negative in DUST: trailing edge z = -chord*sin(twist).
    stations = [(0.08, 3.0), (0.25, 4.0), (0.50, 3.0), (0.75, 2.0), (1.0, 1.0)]
    blade = ['mesh_file_type = parametric', 'el_type = l',
             f'starting_point = {vector([0, stations[0][0]*radius, 0])}', 'reference_chord_fraction = 0.25']
    for i, (r, chord) in enumerate(stations):
        beta = math.degrees(math.atan2(c['wind_speed_m_s']*2/3, omega*r*radius))-6
        blade += [f'chord = {chord}', f'twist = {-beta:.8f}', 'airfoil_table = ./naca0012.c81']
        if i < len(stations)-1:
            blade += [f'span = {(stations[i+1][0]-r)*radius:.8f}', 'sweep = 0', 'dihed = 0',
                      f'nelem_span = {p["elements_per_region"]}', 'type_span = uniform']
    (dest/'blade.in').write_text('\n'.join(blade)+'\n')
    refs, pre = [], []
    for name, row, col, x, y, z in points:
        # Column-major rotation: local x -> global -z; local z -> global x.
        refs += [f'reference_tag = {name}_shaft', 'parent_tag = 0', f'origin = {vector([x,y,z])}',
                 'orientation = (/0,0,-1, 0,1,0, 1,0,0/)', 'multiple = F', 'moving = F',
                 f'reference_tag = {name}_rotor', f'parent_tag = {name}_shaft', 'origin = (/0,0,0/)',
                 'orientation = (/1,0,0, 0,1,0, 0,0,1/)', 'multiple = T', 'moving = F',
                 'multiplicity = {', 'mult_type = rotor', f'n_blades = {c["blades"]}',
                 'rot_axis = (/0,0,1/)', f'rot_rate = {omega:.12g}', 'psi_0 = 0', 'hub_offset = 0', 'n_dofs = 0', '}']
        pre += [f'comp_name = {name}', 'geo_file = blade.in', f'ref_tag = {name}_rotor']
    (dest/'References.in').write_text('\n'.join(refs)+'\n')
    (dest/'dust_pre.in').write_text('\n'.join(pre)+'\nfile_name = geo_input.h5\n')
    xmin, xmax = -2*c['diameter_m'], max(pt[3] for pt in points)+20*c['diameter_m']
    ymin, ymax = min(pt[4] for pt in points)-2*c['diameter_m'], max(pt[4] for pt in points)+2*c['diameter_m']
    zmin, zmax = -c['diameter_m'], c['hub_height_m']+2*c['diameter_m']
    bounds = [xmin,ymin,zmin], [xmax,ymax,zmax]
    # DUST preallocates all octree cells: many small root boxes exhaust memory.
    # One enclosing cube keeps initialization bounded (8**5 leaves).
    box = p.get('box_length_m',max(hi-lo for lo,hi in zip(*bounds)))
    boxes=[math.ceil((hi-lo)/box) for lo,hi in zip(*bounds)]
    solver = f'''basename = ./Output/farm
u_inf = {vector([c['wind_speed_m_s'],0,0])}
rho_inf = {c['density_kg_m3']}
tstart = 0
tend = {steps*dt:.12g}
timesteps = {steps}
dt_out = {dt*p['output_stride']:.12g}
output_start = T
geometry_file = geo_input.h5
reference_file = References.in
vortex_rad = 2.0
fmm = T
fmm_panels = {"T" if p.get("fmm_panels",False) else "F"}
vortstretch = T
diffusion = T
penetration_avoidance = F
n_wake_panels = 1
ndt_update_wake = {wake_stride}
n_wake_particles = {particle_capacity}
particles_box_min = {vector(bounds[0])}
particles_box_max = {vector(bounds[1])}
box_length = {box}
n_box = {vector(boxes)}
octree_origin = {vector(bounds[0])}
n_octree_levels = {p.get('octree_levels',6)}
min_octree_part = 5
multipole_degree = 2
ll_tol = 1e-5
ll_damp = 5
'''
    (dest/'dust.in').write_text(solver)
    meta = dict(config=c, profile=a.profile, layout=a.layout, omega_rad_s=omega, dt_s=dt,
                steps=steps, duration_s=steps*dt, output_stride=p['output_stride'], turbines=points,
                last_row_advection_s=max(pt[3] for pt in points)/c['wind_speed_m_s'],
                particle_upper_bound=particle_upper_bound, particle_capacity=particle_capacity,
                wake_update_stride=wake_stride, octree_boxes=boxes, octree_box_length_m=box,
                polar_sha256=hashlib.sha256((dest/'naca0012.c81').read_bytes()).hexdigest())
    (dest/'case.json').write_text(json.dumps(meta, indent=2)+'\n')
    with (dest/'layout.csv').open('w') as f:
        w=csv.writer(f); w.writerow(['turbine','row','column','x_m','y_m','z_m']); w.writerows(points)
    svg_layout(points, dest/'layout.svg', c['diameter_m'])
    post_input(dest, meta, 1+steps//p['output_stride'])
    print(f'{dest}\n{len(points)} turbine, {steps} passi, dt={dt:.5f}s, durata={steps*dt:.2f}s')
    print(f'Capacità particelle: {particle_capacity:,}; limite conservativo senza uscita dal dominio: {particle_upper_bound:,}')

def svg_layout(points, path, diameter):
    xs=[p[3] for p in points]; ys=[p[4] for p in points]
    scale=min(1000/(max(xs)-min(xs)+diameter*2),450/(max(ys)-min(ys)+diameter*2))
    parts=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 600">',
           '<rect width="1200" height="600" fill="#f4f7fa"/>',
           '<text x="40" y="35" font-size="22">Wind farm — vento lungo +x →</text>']
    for name,r,k,x,y,z in points:
        sx=80+(x-min(xs)+diameter)*scale; sy=90+(max(ys)-y+diameter)*scale
        parts += [f'<circle cx="{sx}" cy="{sy}" r="{diameter*scale/2}" fill="#287e94" opacity="0.7"/>',
                  f'<text x="{sx}" y="{sy-12}" text-anchor="middle" font-size="12">{name}</text>']
    parts += ['<text x="40" y="575" font-size="16">Coordinate in layout.csv; cerchi = diametri dei rotori in pianta (schema)</text>','</svg>']
    path.write_text('\n'.join(parts))

def post_input(dest, meta, count):
    text='data_basename = ./Output/farm\nbasename = ./Postpro/farm\n'
    for name,*_ in meta['turbines']:
        text += f'''analysis = {{
type = integral_loads
name = loads_{name}
start_res = 1
end_res = {count}
step_res = 1
format = dat
component = {name}
reference_tag = {name}_shaft
}}
'''
    text += f'''analysis = {{
type = viz
name = wake
start_res = {count}
end_res = {count}
step_res = 1
format = vtk
wake = T
variable = vorticity
}}
analysis = {{
type = probes
name = hubs
start_res = 1
end_res = {count}
step_res = 1
format = dat
variable = Velocity
input_type = point_list
'''
    for _,_,_,x,y,z in meta['turbines']:
        text+=f'point = {vector([x-meta["config"]["diameter_m"]*0.25,y,z])}\n'
    (dest/'dust_post.in').write_text(text+'}\n')

def run(a):
    dest=ROOT/'runs'/a.case
    meta=json.loads((dest/'case.json').read_text())
    if any((dest/'Output').iterdir()):
        raise SystemExit('Output non vuoto: evita di sovrascrivere risultati.')
    env=os.environ.copy(); env['OMP_NUM_THREADS']=str(a.threads); env['OPENBLAS_NUM_THREADS']='1'
    execution={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'threads':a.threads,'stages':{},'state':'running'}
    memory_gib=getattr(a,'memory_gib',54)
    min_free_disk_gib=getattr(a,'min_free_disk_gib',16)
    def limit_memory():
        limit=int(memory_gib*1024**3)
        resource.setrlimit(resource.RLIMIT_AS,(limit,limit))
    def status_write(status):
        target=dest/'status.json'
        temporary=target.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(status,indent=2)+'\n')
        temporary.replace(target)
    for exe in ('dust_pre','dust','dust_post'):
        binary=shutil.which(exe)
        if not binary:
            raise SystemExit('Carica Spack: source scripts/env.sh')
        if exe == 'dust_post':
            files=list((dest/'Output').glob('farm_res_*.h5'))
            if not files: raise SystemExit('Nessun risultato DUST trovato')
            post_input(dest,meta,len(files))
        start=time.monotonic()
        with (dest/'logs'/f'{exe}.log').open('w') as f:
            process=subprocess.Popen([binary,exe+'.in'],cwd=dest,env=env,stdout=f,stderr=subprocess.STDOUT,preexec_fn=limit_memory)
            peak_rss=0
            guard_error=None
            while process.poll() is None:
                try:
                    process_status=Path(f'/proc/{process.pid}/status').read_text()
                    match=re.search(r'^VmRSS:\s+(\d+)',process_status,re.M)
                    rss=int(match[1])*1024 if match else 0
                    peak_rss=max(peak_rss,rss)
                except (FileNotFoundError,ProcessLookupError):
                    rss=0
                free_disk=shutil.disk_usage(dest).free
                with (dest/'logs'/f'{exe}.log').open('rb') as log:
                    log.seek(0,2); size=log.tell();log.seek(max(0,size-100000)); tail=log.read().decode(errors='replace')
                steps_done=list(re.finditer(r'Step\s+(\d+)\s+of\s+(\d+)\s+simulation time:\s+([\d.]+)',tail))
                current=steps_done[-1] if steps_done else None
                status={'state':'running','stage':exe,'pid':process.pid,'updated_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
                        'elapsed_stage_s':time.monotonic()-start,'rss_gib':rss/1024**3,'peak_rss_gib':peak_rss/1024**3,
                        'free_disk_gib':free_disk/1024**3,'memory_limit_gib':memory_gib,'threads':a.threads}
                if current:
                    status.update(step=int(current[1]),total_steps=int(current[2]),simulation_time_s=float(current[3]),progress_fraction=int(current[1])/int(current[2]))
                    # A short-run linear extrapolation is deliberately not reported as ETA.
                status_write(status)
                if free_disk<min_free_disk_gib*1024**3:
                    guard_error='Spazio disco libero sotto la soglia; risultati già scritti conservati'
                    process.send_signal(signal.SIGTERM)
                    try:process.wait(timeout=20)
                    except subprocess.TimeoutExpired:process.kill()
                    break
                time.sleep(2)
            returncode=process.wait()
        print(f'{exe}: codice {returncode}, {time.monotonic()-start:.2f}s',flush=True)
        execution['stages'][exe]={'binary':binary,'returncode':returncode,'seconds':time.monotonic()-start,'peak_rss_gib':peak_rss/1024**3}
        (dest/'execution.json').write_text(json.dumps(execution,indent=2)+'\n')
        if returncode or guard_error:
            execution['state']='failed';execution['error']=guard_error or f'{exe} return code {returncode}'
            (dest/'execution.json').write_text(json.dumps(execution,indent=2)+'\n')
            status_write(execution)
            raise SystemExit(f'Errore: consulta {dest}/logs/{exe}.log')
        marker={'dust_pre':'DUST PREPROCESSOR end','dust':'Computations Finished','dust_post':'DUST POSTPROCESSOR end'}[exe]
        if marker not in (dest/'logs'/f'{exe}.log').read_text():
            raise SystemExit(f'{exe}: manca il messaggio di completamento, controllare il log')
        if exe=='dust' and len(list((dest/'Output').glob('farm_res_*.h5')))<1+meta['steps']//meta['output_stride']:
            raise SystemExit('Simulazione incompleta: numero di risultati inferiore al previsto')
    analyse(dest,a.average_from)
    execution['state']='complete'
    (dest/'execution.json').write_text(json.dumps(execution,indent=2)+'\n')
    status_write(execution)

def analyse(dest, average_from):
    meta=json.loads((dest/'case.json').read_text()); c=meta['config']
    start=average_from if average_from is not None else meta['duration_s']*0.8
    denom=.5*c['density_kg_m3']*math.pi*(c['diameter_m']/2)**2
    rows=[]
    probe_lines=(dest/'Postpro/farm_hubs.dat').read_text().splitlines()
    probe_header=next(i for i,line in enumerate(probe_lines) if line.startswith('#    t'))
    probes=[[float(v.replace('D','E')) for v in line.split()] for line in probe_lines[probe_header+1:] if line.strip()]
    probes=[p for p in probes if p[0]>=start]
    if not probes: raise SystemExit('Finestra di media senza campioni delle sonde')
    for name,row,col,x,y,z in meta['turbines']:
        paths=list((dest/'Postpro').glob(f'*loads_{name}*.dat'))
        if len(paths)!=1: raise SystemExit(f'Atteso un file carichi per {name}: {paths}')
        data=[]
        for line in paths[0].read_text().splitlines():
            if not line.strip() or line.lstrip().startswith('#'): continue
            nums=[float(v.replace('D','E')) for v in line.split()]
            if nums[0]>=start: data.append(nums)
        if not data: raise SystemExit('Finestra di media senza campioni')
        thrust=statistics.mean(v[3] for v in data)
        torque=statistics.mean(v[6] for v in data)
        power=torque*meta['omega_rad_s']
        ux=statistics.mean(p[1+3*len(rows)] for p in probes)
        powers=[v[6]*meta['omega_rad_s'] for v in data]
        midpoint=(data[0][0]+data[-1][0])/2
        early=[p for p,v in zip(powers,data) if v[0]<=midpoint]
        late=[p for p,v in zip(powers,data) if v[0]>midpoint]
        drift=abs(statistics.mean(late)-statistics.mean(early))/abs(power) if early and late and power else None
        rows.append([name,row,col,len(data),thrust,torque,power,
                     thrust/(denom*c['wind_speed_m_s']**2),power/(denom*c['wind_speed_m_s']**3),
                     ux,1-ux/c['wind_speed_m_s'],statistics.pstdev(powers),drift])
    with (dest/'metrics.csv').open('w') as f:
        w=csv.writer(f);w.writerow(['turbine','row','column','samples','thrust_N','torque_Nm','power_W','Ct','Cp','probe_ux_m_s','probe_deficit','power_std_W','window_drift_fraction']);w.writerows(rows)
    turns=5 if meta['layout']=='isolated' else 10
    mature=start>=1.5*meta['last_row_advection_s']+turns*2*math.pi/meta['omega_rad_s']
    summary={'case':dest.name,'mean_from_s':start,'wake_mature_by_time_criterion':mature,
             'total_aerodynamic_power_W':sum(r[6] for r in rows), 'turbines':len(rows),
             'minimum_Cp':min(r[8] for r in rows),'maximum_Cp':max(r[8] for r in rows),
             'note':'Il criterio temporale non dimostra convergenza; verificare serie, scie e sensibilità numerica.'}
    (dest/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))

def compare(a):
    destinations=[ROOT/'runs'/case for case in (a.staggered,a.aligned,a.isolated)]
    metas=[json.loads((d/'case.json').read_text()) for d in destinations]
    sums=[json.loads((d/'summary.json').read_text()) for d in destinations]
    if [m['layout'] for m in metas]!=['staggered','aligned','isolated']:
        raise SystemExit('Ordine richiesto: sfalsato, allineato, isolato')
    if any(m['config']!=metas[0]['config'] or m['profile']!=metas[0]['profile'] for m in metas):
        raise SystemExit('Il confronto richiede stesso profilo e stessi parametri fisici')
    transient=not all(s['wake_mature_by_time_criterion'] for s in sums)
    if transient and not a.allow_transient:
        raise SystemExit('Scie non mature: usare --allow-transient solo per il rapporto di verifica')
    baseline=sums[2]['total_aerodynamic_power_W']
    if baseline<=0: raise SystemExit('Potenza isolata non positiva: controllare segni e geometria')
    text='# Confronto DUST\n\n'+('**VERIFICA TRANSITORIA: non misura le perdite di scia della wind farm.**\n\n' if transient else '**Criterio temporale soddisfatto; convergenza e validazione ancora da verificare.**\n\n')
    text+='| Caso | Turbine | Potenza aerodinamica (MW) | P / (N P isolata) | Perdita relativa |\n|---|---:|---:|---:|---:|\n'
    for d,s in zip(destinations,sums):
        ratio=s['total_aerodynamic_power_W']/(s['turbines']*baseline)
        text+=f'| {d.name} | {s["turbines"]} | {s["total_aerodynamic_power_W"]/1e6:.6f} | {ratio:.6f} | {100*(1-ratio):.4f}% |\n'
    text+='\n| Fila (1–10) | Sfalsato: P media/turbina (MW) | Allineato: P media/turbina (MW) |\n|---|---:|---:|\n'
    metrics=[]
    for d in destinations[:2]:
        with (d/'metrics.csv').open() as f: metrics.append(list(csv.DictReader(f)))
    for row in range(metas[0]['config']['rows']):
        values=[statistics.mean(float(v['power_W']) for v in rows if int(v['row'])==row)/1e6 for rows in metrics]
        text+=f'| {row+1} | {values[0]:.6f} | {values[1]:.6f} |\n'
    text+='\nPotenza meccanica aerodinamica Qω; nessun rendimento elettrico applicato.\nLe sonde a x_hub−0.25D sono puntuali e non misurano la velocità media sul disco.\n'
    (ROOT/'reports'/a.output).write_text(text)
    print(ROOT/'reports'/a.output)

def main():
    ap=argparse.ArgumentParser(description=__doc__);sub=ap.add_subparsers(dest='command',required=True)
    profiles=json.loads((ROOT/'configs/study.json').read_text())['profiles']
    g=sub.add_parser('generate');g.add_argument('--layout',choices=['staggered','aligned','isolated'],default='staggered');g.add_argument('--profile',choices=list(profiles),default='smoke');g.add_argument('--name')
    r=sub.add_parser('run');r.add_argument('case');r.add_argument('--threads',type=int,default=12);r.add_argument('--average-from',type=float);r.add_argument('--memory-gib',type=float,default=54);r.add_argument('--min-free-disk-gib',type=float,default=16)
    q=sub.add_parser('analyse');q.add_argument('case');q.add_argument('--average-from',type=float)
    b=sub.add_parser('compare');b.add_argument('staggered');b.add_argument('aligned');b.add_argument('isolated');b.add_argument('--allow-transient',action='store_true');b.add_argument('--output',default='comparison.md')
    a=ap.parse_args()
    if a.command=='generate':generate(a)
    elif a.command=='run':run(a)
    elif a.command=='analyse':analyse(ROOT/'runs'/a.case,a.average_from)
    else:compare(a)

if __name__=='__main__':main()
