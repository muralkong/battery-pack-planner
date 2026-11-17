"""Battery pack sizing with explicit voltage, energy and current constraints."""
import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from html import escape
from pathlib import Path

from reporting import cards, chart, page, table


@dataclass
class Design:
    cell_nominal_v: float = 3.2
    cell_capacity_ah: float = 30.0
    cell_min_v: float = 2.5
    cell_max_v: float = 3.65
    cell_max_discharge_a: float = 10.0
    target_nominal_v: float = 12.8
    system_min_v: float = 10.0
    system_max_v: float = 14.6
    load_w: float = 20.0
    target_hours: float = 12.0
    usable_dod: float = .8
    output_efficiency: float = .95
    design_margin: float = 1.0
    series: int | None = None
    parallel: int | None = None


def _ceil(value):
    return max(1, math.ceil(value - 1e-12))


def validate(design):
    for key, value in asdict(design).items():
        if key in ('series', 'parallel'):
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value <= 0):
                raise ValueError(f'{key} must be a positive integer or null')
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f'{key} must be a finite positive number')
    if not design.cell_min_v <= design.cell_nominal_v <= design.cell_max_v:
        raise ValueError('cell_min_v <= cell_nominal_v <= cell_max_v is required')
    if design.system_min_v >= design.system_max_v:
        raise ValueError('system_min_v must be smaller than system_max_v')
    if design.usable_dod > 1 or design.output_efficiency > 1:
        raise ValueError('usable_dod and output_efficiency must be in (0, 1]')
    if design.design_margin < 1:
        raise ValueError('design_margin must be >= 1')


def evaluate(design, series, parallel):
    nominal_v = series * design.cell_nominal_v
    min_v = series * design.cell_min_v
    max_v = series * design.cell_max_v
    capacity_ah = parallel * design.cell_capacity_ah
    nominal_wh = nominal_v * capacity_ah
    usable_wh = nominal_wh * design.usable_dod * design.output_efficiency
    required_wh = design.load_w * design.target_hours * design.design_margin
    pack_current_a = design.load_w / (min_v * design.output_efficiency)
    voltage_ok = min_v >= design.system_min_v - 1e-9 and max_v <= design.system_max_v + 1e-9
    energy_ok = usable_wh >= required_wh - 1e-9
    current_ok = pack_current_a / parallel <= design.cell_max_discharge_a + 1e-9
    return dict(series=series, parallel=parallel, cell_count=series*parallel,
                nominal_voltage_v=nominal_v, min_voltage_v=min_v, max_voltage_v=max_v,
                capacity_ah=capacity_ah, nominal_energy_wh=nominal_wh,
                usable_output_energy_wh=usable_wh, required_output_energy_wh=required_wh,
                expected_runtime_h=usable_wh/design.load_w,
                worst_case_pack_current_a=pack_current_a,
                worst_case_cell_current_a=pack_current_a/parallel,
                voltage_compatible=voltage_ok, energy_sufficient=energy_ok,
                current_sufficient=current_ok, meets_all_constraints=voltage_ok and energy_ok and current_ok)


def plan(design):
    validate(design)
    s_low = _ceil(design.system_min_v / design.cell_min_v)
    s_high = math.floor(design.system_max_v / design.cell_max_v + 1e-12)
    if s_high < s_low:
        feasible_series = []
    else:
        # Avoid a user-controlled unbounded list; only electrical candidates near target matter.
        target = design.target_nominal_v / design.cell_nominal_v
        nearest = min(max(round(target), s_low), s_high)
        feasible_series = sorted(set([s_low, s_high, nearest]))
    if design.series is None:
        if not feasible_series:
            raise ValueError('No series count keeps the full cell voltage range within the system input window. Change the voltage window or cell specifications, or set an explicit series count for a failing comparison.')
        chosen_s = min(feasible_series, key=lambda s: (abs(s*design.cell_nominal_v-design.target_nominal_v),s))
    else:
        chosen_s = design.series
    per_string_wh = chosen_s * design.cell_nominal_v * design.cell_capacity_ah * design.usable_dod * design.output_efficiency
    p_energy = _ceil(design.load_w * design.target_hours * design.design_margin / per_string_wh)
    p_current = _ceil(design.load_w / (chosen_s * design.cell_min_v * design.output_efficiency * design.cell_max_discharge_a))
    recommended_p = max(p_energy, p_current)
    selected_p = design.parallel if design.parallel is not None else recommended_p
    selected = evaluate(design, chosen_s, selected_p)
    candidates = [evaluate(design, chosen_s, p) for p in sorted(set([1,2,3,recommended_p,selected_p]))]
    return {'schema_version':1, 'data_kind':'engineering_calculation', 'input':asdict(design),
            'recommended_parallel_for_selected_series':recommended_p,
            'parallel_required_by_energy':p_energy,'parallel_required_by_current':p_current,
            'feasible_series_integer_range':([s_low,s_high] if feasible_series else None),
            'selected':selected, 'comparison':candidates,
            'limitations':['Constant-power, nominal-energy model; not a cell discharge-curve simulation.',
                           'Cell ratings, temperature derating and aged capacity must be supplied for the actual cell.',
                           'Full-cell-voltage compatibility is independent of the selected DoD and is deliberately conservative.',
                           'No charger, BMS, fuse, wiring or thermal design certification is implied.']}


def make_report(result):
    r, config = result['selected'], result['input']
    status = 'PASS — stated constraints satisfied' if r['meets_all_constraints'] else 'REVIEW — one or more stated constraints failed'
    content = f'<div class="callout {"" if r["meets_all_constraints"] else "warning"}"><strong>{status}</strong><br>입력한 전압 범위·에너지·연속전류 조건에 대한 계산 결과입니다. 모든 셀 수치는 예제 설계 입력이며 실제 제품의 정격을 대체하지 않습니다.</div>'
    content += cards([(f'{r["series"]}S{r["parallel"]}P',f'{r["cell_count"]} cells','selected pack configuration'),('Nominal energy',f'{r["nominal_energy_wh"]:.1f} Wh',f'{r["nominal_voltage_v"]:.2f} V · {r["capacity_ah"]:.1f} Ah'),('Output runtime',f'{r["expected_runtime_h"]:.2f} h',f'at {config["load_w"]:g} W constant load'),('Usable output',f'{r["usable_output_energy_wh"]:.2f} Wh',f'DoD {config["usable_dod"]*100:g}% · efficiency {config["output_efficiency"]*100:g}%')])
    checks = [('Full voltage range',f'{r["min_voltage_v"]:.2f}–{r["max_voltage_v"]:.2f} V',f'{config["system_min_v"]:g}–{config["system_max_v"]:g} V',r['voltage_compatible']),('Usable energy',f'{r["usable_output_energy_wh"]:.2f} Wh',f'>= {r["required_output_energy_wh"]:.2f} Wh',r['energy_sufficient']),('Per-cell current at minimum voltage',f'{r["worst_case_cell_current_a"]:.3f} A',f'<= {config["cell_max_discharge_a"]:g} A',r['current_sufficient'])]
    content += '<section class="panel"><h2>Constraint checks / 설계 조건 확인</h2>'+table(['Check','Calculated','Requirement','Result'],[(a,b,c,'PASS' if d else 'FAIL') for a,b,c,d in checks])+'</section>'
    runtimes = [(item['parallel'],item['expected_runtime_h']) for item in result['comparison']]
    target_h = config['target_hours']*config['design_margin']
    content += chart([('Available runtime',runtimes),('Target with margin',[(x,target_h) for x,_ in runtimes])],'Parallel-count comparison','Parallel strings (P)','Hours',y_bounds=(0,max(max(y for _,y in runtimes),target_h)*1.12))
    content += '<section class="panel"><h2>Candidate configurations</h2>'+table(['S × P','Cells','Nominal Wh','Usable Wh','Runtime h','Cell A','All checks'],[(f'{x["series"]}S{x["parallel"]}P',x['cell_count'],f'{x["nominal_energy_wh"]:.1f}',f'{x["usable_output_energy_wh"]:.2f}',f'{x["expected_runtime_h"]:.2f}',f'{x["worst_case_cell_current_a"]:.3f}','PASS' if x['meets_all_constraints'] else 'FAIL') for x in result['comparison']])+'</section>'
    content += '<section class="panel"><h2>Inputs and equations</h2>'+table(['Input','Value'],config.items())+'<p><code>E_nominal = S × P × V_cell × Ah_cell</code></p><p><code>E_output = E_nominal × DoD × efficiency</code></p><p><code>Runtime = E_output / Load</code></p><p><code>P = max(ceil(required energy / string energy), ceil(pack current / cell current rating))</code></p></section>'
    content += '<section class="panel"><h2>Model scope</h2><ul>'+''.join('<li>'+escape(x)+'</li>' for x in result['limitations'])+'</ul></section>'
    return page('Battery Pack Planner','전압 범위, 사용 가능한 에너지와 셀 전류 조건을 한 화면에서 검토하는 설계 계산 도구.',content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demo',action='store_true',help='Run the built-in 4S/30Ah/20W example')
    parser.add_argument('--config',type=Path,help='JSON input; see data/demo_config.json')
    parser.add_argument('--output',type=Path,default=Path('output'))
    parser.add_argument('--load-w',type=float)
    parser.add_argument('--hours',type=float)
    parser.add_argument('--series',type=int)
    parser.add_argument('--parallel',type=int)
    args=parser.parse_args()
    if args.demo and args.config: parser.error('Choose --demo or --config, not both')
    try:
        raw=json.loads(args.config.read_text(encoding='utf-8-sig')) if args.config else {}
        for key,value in [('load_w',args.load_w),('target_hours',args.hours),('series',args.series),('parallel',args.parallel)]:
            if value is not None: raw[key]=value
        design=Design(**raw)
        result=plan(design)
        args.output.mkdir(parents=True,exist_ok=True)
        (args.output/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
        with (args.output/'comparison.csv').open('w',newline='',encoding='utf-8-sig') as handle:
            writer=csv.DictWriter(handle,fieldnames=list(result['comparison'][0]))
            writer.writeheader();writer.writerows(result['comparison'])
        (args.output/'report.html').write_text(make_report(result),encoding='utf-8')
        r=result['selected']
        print(f'{r["series"]}S{r["parallel"]}P | {r["nominal_energy_wh"]:.1f} Wh nominal | {r["expected_runtime_h"]:.3f} h | constraints={r["meets_all_constraints"]}')
        print(f'Report: {(args.output/"report.html").resolve()}')
        return 0
    except (ValueError,TypeError,OSError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    raise SystemExit(main())
