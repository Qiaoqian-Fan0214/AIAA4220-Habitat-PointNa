"""Assemble report/deck data from actual analysis plus documented run context."""
import argparse
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
ART=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--analysis',type=Path,default=ROOT/'results/analysis')
    parser.add_argument('--context',type=Path,default=ART/'artifact_context.json')
    args=parser.parse_args()
    args.analysis=args.analysis.resolve()
    summary=json.loads((args.analysis/'summary.json').read_text())
    selected=json.loads((args.analysis/'selected_cases.json').read_text())
    context=json.loads(args.context.read_text())
    cfg=json.loads(Path(context['selected_config_path']).read_text())
    n=summary['analysis']['n_episodes_per_method']
    assert n>=100 and len(summary['analysis']['splits'])==3
    pooled={r['method']:r for r in summary['summary'] if r['group_type']=='pooled'}
    assert all(m in pooled for m in ['baseline','recovery','ablation','oracle'])
    b,r,a,o=[pooled[m] for m in ['baseline','recovery','ablation','oracle']]
    diffs={x['metric']:x for x in summary['paired_comparisons'] if x['group_type']=='pooled' and x['comparison']=='recovery-baseline'}
    def est(row,m,percent=False):
        scale=100 if percent else 1
        return f"{row[m+'_mean']*scale:.1f} [{row[m+'_ci_low']*scale:.1f}, {row[m+'_ci_high']*scale:.1f}]" if percent else f"{row[m+'_mean']:.3f} [{row[m+'_ci_low']:.3f}, {row[m+'_ci_high']:.3f}]"
    ds,du=diffs['spl'],diffs['success']
    spl_sentence=f"Mean SPL changed from {b['spl_mean']:.3f} to {r['spl_mean']:.3f} (paired difference {ds['mean_difference']:+.3f}, 95% CI [{ds['ci_low']:+.3f}, {ds['ci_high']:+.3f}])."
    success_sentence=f"Success changed from {100*b['success_mean']:.1f}% to {100*r['success_mean']:.1f}% ({100*du['mean_difference']:+.1f} percentage points, 95% CI [{100*du['ci_low']:+.1f}, {100*du['ci_high']:+.1f}])."
    positive=ds['ci_low']>0
    result_conclusion=("The interval supports a positive SPL improvement on these episodes." if positive else
                       "The interval supports a decrease in SPL on these episodes." if ds['ci_high']<0 else
                       "The SPL interval includes zero and does not establish a directional change on these episodes.")
    main_rows=[]
    labels={'baseline':'Baseline','recovery':'Recovery','ablation':'No commitment','oracle':'Oracle'}
    for m in ['baseline','recovery','ablation','oracle']:
        row=pooled[m]
        main_rows.append([labels[m],est(row,'success',True),est(row,'spl'),f"{row['collisions_mean']:.1f}",f"{row['action_count_mean']:.1f}"])
    set_rows=[]
    for split in summary['analysis']['splits']:
        rr={x['method']:x for x in summary['summary'] if x['group_type']=='split' and x['group']==split}
        set_rows.append([split,rr['baseline']['n'],f"{100*rr['baseline']['success_mean']:.1f} / {100*rr['recovery']['success_mean']:.1f}",f"{rr['baseline']['spl_mean']:.3f} / {rr['recovery']['spl_mean']:.3f}",f"{rr['recovery']['spl_mean']-rr['baseline']['spl_mean']:+.3f}"])
    cases=selected['cases']
    successes=[c for c in cases if c['category']=='success']
    failures=[c for c in cases if c['category']=='failure']
    assert len(successes)>=2 and len(failures)>=2
    texts=[]
    for c in cases:
        cb,cr=c['baseline'],c['recovery']
        scene=Path(cr['scene_id']).stem
        label=c['role'].replace('_',' ')
        attempt='one attempt' if cr['recovery_count']==1 else f"{cr['recovery_count']} attempts"
        texts.append(f"Episode {cr['episode_id']} ({label}). Recovery uses {attempt} and finishes {cr['distance_to_goal']:.2f} m from the goal. "+context.get('case_interpretations',{}).get(c['key'],''))
    gap=o['spl_mean']-r['spl_mean']
    out={
      'verified_real_results':context['verified_real_results'],
      'test_n':n,'selected_config':cfg,
      'abstract':f"This project reproduces a reactive PointGoal controller in Habitat and tests one bounded collision-recovery modification. The modified policy infers motion stalls from consecutive relative-goal observations and temporarily commits to a detour. Neither experimental policy receives maps, depth, simulator coordinates or oracle actions. Parameters are selected on {context['dev_n']} separate development episodes, then frozen. Evaluation uses {n} paired test episodes across three disjoint lists. {spl_sentence} {success_sentence} {result_conclusion} The analysis reports all failures, interaction costs, a no-commitment ablation and an oracle reference, while restricting conclusions to the evaluated scenes.",
      'baseline_evidence':context['baseline_evidence'],
      'baseline_slide_evidence':context['baseline_slide_evidence'],
      'parameter_rows':[['Stopping distance','< 0.2 m'],['Alignment threshold','15 degrees'],['Stall displacement','< 0.03 m'],['Consecutive blocked forwards',str(cfg['blocked_steps'])],['Recovery turn',str(cfg['recovery_turn_deg'])+' degrees'],['Committed forward actions',str(cfg['recovery_forward_steps'])],['Simulator turn increment',str(context['turn_angle_deg'])+' degrees'],['Simulator forward increment',str(context['forward_step_m'])+' m']],
      'protocol_text':f"The experiment uses the course configuration benchmark/nav/pointnav/pointnav_habitat_test.yaml with the official Habitat test scenes and PointNav dataset. The split seed is 20261112. {context['dev_n']} development episodes come from the official train split, without training a policy. Test episodes are sampled from the official test split. Development sampling excludes test keys and identical start, rotation and goal tuples. The {n} test episodes are allocated to three lists with sizes "+', '.join(str(v) for v in summary['analysis']['splits'].values())+f". Each list balances the {summary['analysis']['n_scenes']} scenes. Four development candidates vary only the recovery turn and committed forward distance. "+context.get('selection_text',''),
      'results_lead':spl_sentence+' '+success_sentence,
      'main_table':{'headers':['Method','Success % [CI]','SPL [CI]','Collisions','Actions'],'rows':main_rows},
      'set_table':{'headers':['Set','Episodes','Success B / R %','SPL B / R','SPL difference'],'rows':set_rows},
      'main_results_figure':str(args.analysis/'main_results.png'),
      'trajectory_figure':str(args.analysis/'trajectories_overview.png'),
      'paired_text':result_conclusion+f" Mean final geodesic distance falls from {b['distance_to_goal_mean']:.3f} m to {r['distance_to_goal_mean']:.3f} m, while SoftSPL changes from {b['soft_spl_mean']:.3f} to {r['soft_spl_mean']:.3f}. The oracle achieves SPL {o['spl_mean']:.3f}, leaving a recovery-to-oracle gap of {gap:.3f}. This is a privileged reference, not a same-information policy comparison.",
      'cases_intro':'Two recovery successes and two failures are selected after evaluation using the documented deterministic rule. Successes prioritize rescued baseline failures. Failures include a regression and a persistent hard failure. All four selected examples are from Skokloster Castle. These illustrations explain behavior; the entire test set determines performance.',
      'case_texts':texts,
      'collision_text':f"Across all test episodes, mean collision flags change from {b['collisions_mean']:.1f} to {r['collisions_mean']:.1f} and mean actions from {b['action_count_mean']:.1f} to {r['action_count_mean']:.1f}. These measures are reported together because fewer collisions alone do not imply successful navigation. "+context.get('behavior_text',''),
      'ablation_text':f"Removing only the committed forward detour yields Success {100*a['success_mean']:.1f}% and SPL {a['spl_mean']:.3f}, compared with {100*r['success_mean']:.1f}% and {r['spl_mean']:.3f} for full recovery. The descriptive SPL difference is {r['spl_mean']-a['spl_mean']:+.3f}. "+context.get('ablation_interpretation','This ablation probes whether temporary movement away from the goal is useful, rather than treating the turn alone as a complete recovery.'),
      'environment_text':context['environment_text'],
      'reproducibility_text':context['reproducibility_text'],
      'conclusion':spl_sentence+' '+result_conclusion+' The experiment isolates the effect of a small memory-based recovery routine and documents its limitations through paired failures and the oracle gap.',
      'references':[
        '[1] Savva, M., et al. Habitat: A Platform for Embodied AI Research. ICCV, 2019. https://arxiv.org/abs/1904.01201',
        '[2] Habitat-Lab contributors. Habitat-Lab source and PointNav quickstart. https://github.com/facebookresearch/habitat-lab and https://aihabitat.org/docs/habitat-lab/quickstart.html. Exact source commit is recorded with the experiment.',
        '[3] Anderson, P., et al. On Evaluation of Embodied Navigation Agents. arXiv:1807.06757, 2018. https://arxiv.org/abs/1807.06757',
        '[4] AIAA4220 Embodied AI. Final Simulation Project Handbook. Fall 2026, Track 5. Course-supplied document.',
        '[5] Habitat-Sim contributors. Habitat-Sim software and dataset downloader. https://github.com/facebookresearch/habitat-sim. Exact package version and dataset hashes are recorded with the experiment.'
      ],
      'deck_takeaway':f"SPL {b['spl_mean']:.3f} to {r['spl_mean']:.3f}\nSuccess {100*b['success_mean']:.1f}% to {100*r['success_mean']:.1f}%",
      'protocol_slide_rows':[['Development',f"{context['dev_n']} episodes for parameter selection"],['Held-out test',f"{n} paired episodes in 3 disjoint lists"],['Fixed budget','500 actions per episode, identical starts and goals'],['Policy inputs','PointGoal only plus finite internal memory']],
      'deck_result_sentence':f"Paired SPL difference {ds['mean_difference']:+.3f}\n95% CI [{ds['ci_low']:+.3f}, {ds['ci_high']:+.3f}]",
      'cost_chart':{m:[round(pooled[x][m+'_mean'],1) for x in ['baseline','recovery','ablation']] for m in ['collisions','action_count']},
      'cost_sentence':f"SPL measures traveled distance. In-place turns and zero-motion collisions do not directly increase path length.",
      'success_figures':[str(args.analysis/c['figure_png']) for c in successes[:2]],
      'failure_figures':[str(args.analysis/c['figure_png']) for c in failures[:2]],
      'successes_figure':str(args.analysis/'trajectories_successes.png'),
      'failures_figure':str(args.analysis/'trajectories_failures.png'),
      'success_case_sentence':context.get('success_case_sentence','Paired examples illustrate where a committed detour changes the outcome. Selection is explanatory and does not replace full-test statistics.'),
      'failure_case_sentence':context.get('failure_case_sentence','Recovery can still revisit obstacles or exhaust its action budget. A local rule does not guarantee a route through a complex layout.'),
      'ablation_slide_sentence':f"No-commitment ablation SPL: {a['spl_mean']:.3f}; full recovery: {r['spl_mean']:.3f}",
      'reproducibility_slide':context['reproducibility_slide']
    }
    extra=json.loads((ROOT/'results/followup/summary.json').read_text())
    pairs=extra['original_outcomes']
    both=pairs['1_to_1']
    rescued=pairs['0_to_1']
    out['outcome_rows']=[[label,str(pairs[key]['n'])] for key,label in [('0_to_1','Only recovery reached the goal'),('1_to_0','Only baseline reached the goal'),('1_to_1','Both reached the goal'),('0_to_0','Both timed out')]]
    out['paired_tradeoff']=(f"Recovery rescued {rescued['n']} tasks and lost {pairs['1_to_0']['n']}. On the {both['n']} tasks both policies completed, mean SPL fell from {both['left']['spl']:.3f} to {both['right']['spl']:.3f}. On the rescued tasks, actions fell from {rescued['left']['action_count']:.0f} to {rescued['right']['action_count']:.0f} on average. These descriptive groups explain the overall gain in goal completion.")
    follow=extra['followup_means']
    out['followup_rows']=[[label,f"{round(150*follow[m]['success'])}/150",f"{follow[m]['spl']:.3f}",f"{follow[m]['collisions']:.1f}",f"{follow[m]['action_count']:.1f}"] for m,label in [('baseline','Reactive baseline'),('recovery','Original recovery'),('progress','Six-step check')]]
    change=extra['followup_progress_minus_original']['paired']['spl']
    out['followup_effect']=f"Mean SPL difference {change['delta']:+.3f} (paired 95% CI {change['ci95'][0]:+.3f} to {change['ci95'][1]:+.3f})."
    (ART/'artifact_data.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
    print(ART/'artifact_data.json')

if __name__=='__main__':main()
