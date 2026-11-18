import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { Presentation, PresentationFile } from '/Users/leyiwu/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.dirname(HERE);
const WORKSPACE = '/Users/leyiwu/Documents/Codex/2026-11-12/ni';
const OUT = path.join(WORKSPACE, 'outputs/habitat_project');
const TMP = path.join(HERE, 'build');
const SKILL = '/Users/leyiwu/.codex/plugins/cache/openai-primary-runtime/presentations/26.1112.11011/skills/presentations';
const PYTHON = '/Users/leyiwu/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3';
process.env.RUNTIME_NODE_MODULES='/Users/leyiwu/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules';
const { finalizePresentation, resolvePresentationFont, applyPresentationChartFont } = await import(pathToFileURL(path.join(SKILL, 'container_tools/artifact_tool_utils.mjs')));
const d = JSON.parse(await fs.readFile(path.join(HERE, 'artifact_data.json'), 'utf8'));
if (d.verified_real_results !== true) throw Error('Verified results required');
await fs.mkdir(TMP, {recursive:true});
await fs.mkdir(OUT, {recursive:true});
// Arial is available to both the native artifact renderer and bundled LibreOffice.
const font = resolvePresentationFont({fontFamily:'Arial'});
const presentation = Presentation.create({slideSize:{width:1280,height:720}});
const C={ink:'#112B3C', muted:'#52616C', accent:'#087F8C', rust:'#B95731', bg:'#FFFFFF',gray:'#E6EDF1'};
function text(slide,t,x,y,w,h,size=28,color=C.ink,bold=false){
  const s=slide.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});
  s.text=t;s.text.style={typeface:font,fontSize:size,color,bold,verticalAlignment:'middle',wrap:'square'}; return s;
}
function slide(title,notes){
  const s=presentation.slides.add();s.background.fill=C.bg;
  text(s,title,64,44,1150,74,44,C.ink,true);
  text(s,`${presentation.slides.items.length}`,1180,670,40,25,17,C.muted);
  s.speakerNotes.text=notes+'\n\nEvidence: project raw per-episode CSV, frozen episode lists, source hashes and analysis summary. Course: AIAA4220 Final Simulation Project Handbook, Track 5.';
  return s;
}
function lines(s,items,x=70,y=160,w=1130,size=29,gap=100){
  items.forEach((t,i)=>text(s,t,x,y+i*gap,w,gap-12,size));
}
function table(s,headers,rows,x=66,y=150,w=1140,h=360,widths=null,size=23){
  const values=[headers,...rows];const tb=s.tables.add({rows:values.length,columns:headers.length,left:x,top:y,width:w,height:h,values,...(widths?{columnWidths:widths}:{})});
  tb.borders.assign({style:'solid',fill:'#D9D9D9',width:1});
  for(let r=0;r<values.length;r++)for(let c=0;c<headers.length;c++){
    const cell=tb.getCell(r,c);cell.fill=r===0?C.ink:(r%2===0?'#EEF4F6':'#FFFFFF');
    cell.text.style={typeface:font,fontSize:size,bold:r===0,color:r===0?'#FFFFFF':C.ink};
  }return tb;
}
async function image(s,file,x,y,w,h){
  const b=await fs.readFile(file);s.images.add({blob:b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength),contentType:'image/png',alt:path.basename(file),fit:'contain',position:{left:x,top:y,width:w,height:h}});
}
{
 const s=slide('Collision Recovery for Reactive PointNav','建议 30 秒。介绍任务和唯一主要改动：通过运动停滞检测触发短暂绕行，不训练神经网络。所有结果来自真实仿真，不能把人工规则称为学习策略。');
 text(s,'AIAA4220 Embodied AI',70,150,1000,50,30,C.accent,true);
 text(s,'A controlled Habitat navigation experiment',70,225,1040,110,49,C.ink,true);
 text(s,d.deck_takeaway,70,390,1100,140,32);
 text(s,`${d.test_n} paired test episodes  /  3 disjoint sets  /  no policy training`,70,590,1100,50,24,C.muted);
}
{
 const s=slide('The PointNav task','建议 40 秒。机器人只知道目标相对自己的距离和方向。对准目标不代表前方能通过。这里研究一个局部反应式控制器的弱点，不声称解决通用导航。\nSource: https://aihabitat.org/docs/habitat-lab/quickstart.html');
 lines(s,['Input: target distance and bearing in the agent frame','Actions: stop, forward, turn left, turn right','A target can lie behind an obstacle that blocks forward motion','Question: can bounded recovery improve Success and SPL?'],70,155,1140,30,112);
}
{
 const s=slide('The required reactive baseline','建议 40 秒。按顺序解释停止、转向、前进。强调两个方法具有相同的观测输入、动作集合、起点目标和评估脚本。地图只是事后分析。');
 table(s,['Condition','Action'],[['Distance < 0.2 m','Stop'],['Absolute bearing > 15 degrees','Turn toward the target'],['Otherwise','Move forward']],70,155,1120,250,[650,470],30);
 text(s,'Exact baseline reproduced before adding recovery',70,460,1120,55,31,C.accent,true);
 text(s,d.baseline_slide_evidence,70,535,1120,90,24,C.muted);
}
{
 const s=slide('One modification with finite memory','建议 55 秒。前进不会改变朝向，因此连续 PointGoal 向量差的模可以估计平面位移，避免只看距离而误判侧滑。介绍停滞触发、转向、前进承诺、恢复基线，接近目标时仍立即停止。');
 lines(s,[`Detect motion below 0.03 m after ${d.selected_config.blocked_steps} consecutive forward actions`,`Turn ${d.selected_config.recovery_turn_deg} degrees, then attempt ${d.selected_config.recovery_forward_steps} forward steps`,'Alternate detour side when recovery is repeated','Resume goal alignment after the bounded detour'],70,145,1140,29,105);
 text(s,'Hypothesis: fewer repeated blockages, with a possible detour cost',70,600,1140,55,27,C.accent,true);
}
{
 const s=slide('A fixed paired evaluation','建议 45 秒。开发集用于选择恢复参数，测试前冻结。三个测试集合互不重叠。bootstrap 在组内重采样并保持方法间 episode 配对，区间只反映这些场景的 episode 不确定性。');
 table(s,['Design choice','Implementation'],d.protocol_slide_rows,68,145,1140,355,[380,760],25);
 text(s,'5,000 stratified paired bootstrap resamples for 95% intervals',70,540,1140,55,27,C.accent,true);
 text(s,'Oracle is a separate reference. It never supplies actions to the policies.',70,604,1140,44,23,C.muted);
}
{
 const s=slide('Results on the held-out episodes','建议 65 秒。先讲 SPL 的配对差异及置信区间，再讲 Success。一定说明失败 episode 仍然在分母中。不要把 oracle 比较称为公平的同信息策略比较，因为 oracle 具有特权信息。');
 table(s,d.main_table.headers,d.main_table.rows,65,145,1150,320,[190,280,250,200,230],23);
 text(s,d.deck_result_sentence,70,505,1140,98,29,C.accent,true);
 text(s,'Brackets: 95% bootstrap intervals. Costs average over successes and failures.',70,625,1140,35,21,C.muted);
}
{
 const s=slide('Interaction cost and path efficiency','建议 45 秒。SPL 不直接惩罚原地转向或不产生位移的撞墙，所以还需报告动作数和碰撞。解释这些成本与成功率的关系，不把降低撞墙次数自动等同于到达目标。');
 for(const [i,metric] of ['collisions','action_count'].entries()){
   const ch=s.charts.add('bar',{position:{left:65+i*590,top:160,width:560,height:390},title:i?'Actions per episode':'Collisions per episode',titleTextStyle:{fontSize:26},categories:['Baseline','Recovery','No commitment'],series:[{name:i?'Actions':'Collisions',values:d.cost_chart[metric],fill:i?C.accent:C.rust}],hasLegend:false,barOptions:{direction:'column',grouping:'clustered',gapWidth:90},dataLabels:{showValue:true,position:'outEnd',numberFormatCode:'0.0',textStyle:{fontSize:20}},yAxis:{min:0,textStyle:{fontSize:19},majorGridlines:{fill:C.gray,width:1}},xAxis:{textStyle:{fontSize:20}}});applyPresentationChartFont(ch,{fontFamily:font});
 }
 text(s,d.cost_sentence,70,588,1130,68,26,C.muted);
}
{
 const s=slide('Successful recovery cases','建议 50 秒。两个例子按记录在案的规则选择，用来解释机制，而不是估计平均性能。指出基线受阻的地点以及改进绕行的路径。地图和真实位置只进入评估器。');
 await image(s,d.successes_figure,50,128,1180,430);
 text(s,d.success_case_sentence,70,556,1130,100,25);
}
{
 const s=slide('Failure cases and method limits','建议 60 秒。诚实解释恢复仍失败的情况。局部规则可能返回同一障碍，也不能替代全局规划。对比失败和退步的案例，说明动作预算和绕行选择的影响。');
 await image(s,d.failures_figure,50,128,1180,430);
 text(s,d.failure_case_sentence,70,556,1130,100,25);
}
{
 const s=slide('Recovery rescued 36 tasks and lost two','建议 35 秒。逐个配对，36 个原本失败的任务获救，2 个退步，净增 34 个。两种都成功的 109 个任务里 SPL 略降，说明总提升主要来自到达率。仅限这两个场景。');
 table(s,['Outcome on the same start and goal','Tasks'],d.outcome_rows,70,140,1120,325,[850,270],26);
 text(s,'On the 109 shared successes, mean SPL went from 0.982 to 0.956.',70,487,1140,66,27,C.ink,true);
 text(s,'The main gain came from reaching more goals in these two scenes.',70,568,1140,62,26,C.accent,true);
}
{
 const s=slide('Appendix  Per-set results and reproducibility','备用页。三组是固定的不重叠 episode 集合，不是训练随机种子。引用：Habitat-Lab quickstart and stable source; Anderson et al., On Evaluation of Embodied Navigation Agents, arXiv:1807.06757; course handbook.\nAI disclosure: OpenAI Codex assisted implementation, debugging, execution, analysis and drafting. Students must verify the work and complete their contribution declaration.\n'+d.references.join('\n'));
 table(s,d.set_table.headers,d.set_table.rows,65,145,1150,250,[190,220,230,240,270],23);
 text(s,d.reproducibility_slide,70,443,1140,100,25);
 text(s,'Substantial AI assistance is disclosed in the report appendix.',70,590,1130,55,24,C.muted);
}

{
 const s=slide('Appendix  Testing a slower stall trigger','备用页。已知失败案例 142 用新规则 52 步到达，另外四个原失败任务仍超时。换到同两场景另 150 个未用任务，原恢复 142 成功，新规则 140 成功，SPL 差区间跨零，仍保留原恢复为主方案。');
 text(s,'150 fresh episodes in the same two scenes',70,125,1130,55,28,C.accent,true);
 table(s,['Policy','Goals reached','Mean SPL','Collisions','Actions'],d.followup_rows,70,205,1140,225,[300,220,180,220,220],24);
 text(s,d.followup_effect,70,451,1130,65,26);
 text(s,'The longer check fixed case 142 in a diagnostic replay. On fresh episodes it lost two successes and raised collisions.',70,537,1130,100,26,C.ink,true);
}
for (const [i,s] of presentation.slides.items.entries()){
  const blob=await presentation.export({slide:s,format:'png',scale:1});
  await fs.writeFile(path.join(TMP,`slide-${String(i+1).padStart(2,'0')}.png`),new Uint8Array(await blob.arrayBuffer()));
}
const candidate=path.join(TMP,'slides_candidate.pptx');
await (await PresentationFile.exportPptx(presentation)).save(candidate);
const finalPath=path.join(OUT,process.env.SLIDES_FILENAME || 'slides.pptx');
const result=await finalizePresentation({workspaceDir:WORKSPACE,candidatePath:candidate,finalPath,
  pythonExecutable:PYTHON,integrityValidatorPath:path.join(SKILL,'container_tools/inspect_presentation_package_integrity.py'),
  layoutValidatorPath:path.join(SKILL,'container_tools/inspect_presentation_layout_geometry.py'),
  layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit','--validate-bullet-geometry',...[3,5,6,11].flatMap(n=>['--require-native-table-slide',String(n)])],
  requiredNativeTableOwnerSlides:[3,5,6,11],requiredNativeChartOwnerSlides:[7],
  materializeLiteralChartWorkbooks:true,
  fontPolicy:{basis:'design',families:[font]},verifyArtifactToolImport:true,
  receiptPath:path.join(TMP,`${path.basename(finalPath,'.pptx')}.validation.json`)});
console.log(JSON.stringify(result));
