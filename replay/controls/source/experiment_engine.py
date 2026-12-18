"""Frozen A/B/C/F engine. No reference access, model-generated code execution, or API credentials here."""
import copy, hashlib, json, math, time
from dataclasses import dataclass,field,asdict
from pathlib import Path
from certified_backend import validate,RealDiagnosis,verify_conflict
from exact_evaluator import json_dumps,json_loads,stable_hash
from decimal import Decimal

VERSION='restricted_repair_v1.0'

def digest(x):return stable_hash(x)

def visible_prompt(task,state,feedback):
    return dict(task=task['description'],block_descriptions=copy.deepcopy(task['block_descriptions']),
        model=copy.deepcopy(state),feedback=copy.deepcopy(feedback),
        output_schema={'block':'existing block id','rows':[{'name':'unique row name','coeff':{'existing variable':1},'sense':'<= or >= or ==','rhs':1}]})

def public_feedback(result):
    r={'status':result['status']}
    if result['status']=='infeasible':
        members=result.get('iis',[])
        r.update(constraints=[x['name'] for x in members],blocks=[x['block'] for x in members],
                 conflict_minimal=bool(result.get('row_minimal_verified',False)),
                 conflict_infeasible_certified=bool(result.get('conflict_infeasible_certified',False)))
    return r

@dataclass
class Node:
    id:int
    model:dict
    parent:object=None
    depth:int=0
    children:list=field(default_factory=list)
    provenance:dict=field(default_factory=dict)
    feedback:dict=field(default_factory=dict)
    feedback_source_hash:str=''
    diagnosis:dict=field(default_factory=dict)
    visits:int=0
    value:float=0
    rewards:float=0
    penalties:float=0
    terminal:bool=False
    blocked:bool=False
    exhausted:bool=False
    @property
    def q(self):return self.value/self.visits if self.visits else 0.

class Engine:
    def __init__(self,task,mode,budget=8,backend=None,checkpoint=None,identity=None):
        if mode not in ('A','B','C','F') or budget<1:raise ValueError('Invalid mode or budget')
        # References, review and injection fields are deliberately not retained by the engine.
        self.task={k:copy.deepcopy(task[k]) for k in ('description','block_descriptions','initial')}
        self.mode=mode;self.width=1 if mode in ('A','F') else 3;self.budget=budget;self.depth_limit=8
        self.backend=backend or RealDiagnosis();self.checkpoint=Path(checkpoint) if checkpoint else None
        self.identity=identity or {};self.nodes={};self.events=[];self.attempts=0;self.next_id=1
        self.feasible=[];self.selected_output=None;self.finished=False;self.stop_reason=None;self.started=time.perf_counter()
        self.elapsed_before=0.;self.pending_request=None
        if self.checkpoint and self.checkpoint.exists():
            self.restore();return
        root=Node(0,copy.deepcopy(task['initial']));self.diagnose(root);self.nodes[0]=root
        if root.terminal:
            self.feasible.append(dict(node_id=0,attempt=0,model=copy.deepcopy(root.model)))
            self.selected_output=copy.deepcopy(self.feasible[0])
        self.save()
    def diagnose(self,node):
        try:r=self.backend(node.model)
        except Exception as e:r=dict(status='solver_error',error_type=type(e).__name__)
        node.diagnosis=r;node.feedback=({'status':r['status'],'conflict_details':'masked'} if self.mode=='F' else public_feedback(r));node.feedback_source_hash=digest(node.model)
        node.terminal=r['status']=='feasible'
        node.blocked=r['status'] not in ('feasible','infeasible')
    def _score(self,parent,child,without_penalty=False):
        q=(child.rewards if without_penalty else child.value)/child.visits if child.visits else 0.
        return q+math.sqrt(max(parent.visits,1))/(self.width*(1+child.visits))
    def select(self):
        node=self.nodes[0];snapshots=[]
        while True:
            if node.terminal or node.blocked or node.exhausted or node.depth>=self.depth_limit:
                if node.parent is None:return None,snapshots
                node.exhausted=True;node=self.nodes[node.parent];continue
            if len(node.children)<self.width:return node,snapshots
            available=[self.nodes[i] for i in node.children if not (self.nodes[i].terminal or self.nodes[i].blocked or self.nodes[i].exhausted) and self.nodes[i].depth<self.depth_limit]
            if not available:node.exhausted=True;continue
            best=max(available,key=lambda c:self._score(node,c))
            no_penalty=max(available,key=lambda c:self._score(node,c,True))
            snapshots.append(dict(parent=node.id,selected=best.id,
              no_penalty_local_choice=no_penalty.id,local_choice_changed=best.id!=no_penalty.id,
              candidates=[dict(node_id=c.id,visits=c.visits,value=c.value,q=c.q,rewards=c.rewards,
                penalties=c.penalties,score=self._score(node,c),score_without_penalty=self._score(node,c,True)) for c in available]))
            node=best
    def _validate_action(self,model,action):
        if not isinstance(action,dict) or set(action)!={'block','rows'}:raise ValueError('Invalid action keys')
        if action['block'] not in model['blocks'] or not isinstance(action['rows'],list) or not action['rows']:raise ValueError('Invalid block or rows')
        for r in action['rows']:
            if not isinstance(r,dict) or set(r)!={'name','coeff','sense','rhs'}:raise ValueError('Invalid row keys')
            if not isinstance(r['name'],str) or not r['name'] or not isinstance(r['coeff'],dict):raise ValueError('Invalid row name or coefficients')
            if any(isinstance(v,bool) or not isinstance(v,(int,float,Decimal)) for v in list(r['coeff'].values())+[r['rhs']]):raise ValueError('Non-numeric coefficients')
        new=copy.deepcopy(model);new['blocks'][action['block']]=copy.deepcopy(action['rows']);validate(new)
        return new
    def update(self,child):
        members=[];producers=set();r=child.diagnosis
        certified=r['status']=='infeasible' and bool(r.get('row_minimal_verified',False)) and bool(r.get('conflict_infeasible_certified',False)) and verify_conflict(child.model,r)
        if r['status']=='infeasible':
            for item in r.get('iis',[]):
                producer=child.provenance.get(item.get('block'))
                if producer is not None:producers.add(producer)
                members.append(dict(row=item.get('name'),block=item.get('block'),producer=producer,
                   producer_kind='initial' if producer is None else 'current' if producer==child.id else 'proper_ancestor'))
        proper=sorted(producers-{child.id});amount=1/len(producers) if self.mode=='C' and certified and producers else 0.
        penalty={i:amount for i in producers} if amount else {}
        reward=1. if r['status']=='feasible' else 0.;nid=child.id;updates=[]
        while nid is not None:
            n=self.nodes[nid];before=dict(N=n.visits,W=n.value,Q=n.q)
            n.visits+=1;n.rewards+=reward;n.penalties+=penalty.get(nid,0);n.value+=reward-penalty.get(nid,0)
            updates.append(dict(node_id=nid,before=before,reward=reward,penalty=penalty.get(nid,0),after=dict(N=n.visits,W=n.value,Q=n.q)))
            nid=n.parent
        return dict(conflict_certified=certified,members=members,all_producers=sorted(producers),
          current_only=bool(producers) and not proper,proper_ancestor_producers=proper,
          historical_opportunity=bool(proper),penalty_total=sum(penalty.values()),penalties=penalty,updates=updates)
    def run(self,policy):
        if self.finished:return self.result()
        if self.mode in ('A','F') and self.selected_output:
            self.stop_reason='first_feasible_return';self.finished=True;self.save();return self.result()
        while self.attempts<self.budget or self.pending_request:
            recovering=bool(self.pending_request)
            if recovering:
                if not hasattr(policy,'recover'):raise RuntimeError('In-flight request unresolved; do not automatically resend')
                event=copy.deepcopy(self.pending_request['event']);selected=self.nodes[event['selected_node']]
                visible=visible_prompt(self.task,selected.model,selected.feedback)
            else:
                selected,selection=self.select()
                if selected is None:self.stop_reason='no_expandable_nodes';break
                assert selected.feedback_source_hash==digest(selected.model)
                self.attempts+=1;visible=visible_prompt(self.task,selected.model,selected.feedback)
                event=dict(attempt=self.attempts,selected_node=selected.id,depth=selected.depth,
                  model_hash=digest(selected.model),feedback_source_hash=selected.feedback_source_hash,
                  selection_snapshots=selection,visible_prompt_hash=digest(visible),
                  phase='post_return' if self.selected_output else 'pre_return')
                self.pending_request=dict(attempt=self.attempts,selected_node=selected.id,event=copy.deepcopy(event))
                self.save() # Reserve attempt before invoking policy; never silently replay a sent request.
            generation_started=time.perf_counter()
            try:
                meta=dict(attempt=self.attempts,node_id=selected.id)
                reply=policy.recover(visible,meta) if recovering else policy.generate(visible,meta)
                action=reply['action'];event['usage']=reply.get('usage');event['response_meta']=reply.get('meta',{})
            except Exception as e:
                if getattr(e,'pause_required',False):
                    if not getattr(e,'sent',True) and not recovering:
                        self.attempts-=1;self.pending_request=None
                    self.save();raise
                self.pending_request=None;event.update(status='generation_failure',error_type=type(e).__name__,generation_seconds=time.perf_counter()-generation_started,
                    error_stage=getattr(e,'stage','generation'),usage=getattr(e,'usage',None),response_meta=getattr(e,'meta',{}))
                self.events.append(event);self.save();continue
            event['generation_seconds']=time.perf_counter()-generation_started
            self.pending_request=None
            try:new=self._validate_action(selected.model,action)
            except Exception as e:
                event.update(status='invalid_action',error_type=type(e).__name__,action=action)
                self.events.append(event);self.save();continue
            child=Node(self.next_id,new,parent=selected.id,depth=selected.depth+1,provenance=dict(selected.provenance))
            self.next_id+=1;child.provenance[action['block']]=child.id
            self.diagnose(child);self.nodes[child.id]=child;selected.children.append(child.id)
            credit=self.update(child)
            if child.terminal:
                self.feasible.append(dict(node_id=child.id,attempt=self.attempts,model=copy.deepcopy(new)))
                if self.selected_output is None:self.selected_output=copy.deepcopy(self.feasible[-1])
            event.update(status=child.diagnosis['status'],child_node=child.id,action=action,
                         diagnosis=child.diagnosis,credit=credit,candidate_hash=digest(new),
                         stored_block_changed=selected.model['blocks'][action['block']]!=new['blocks'][action['block']])
            self.events.append(event);self.save()
            if self.mode in ('A','F') and self.selected_output:
                self.stop_reason='first_feasible_return';break
        self.stop_reason=self.stop_reason or 'budget_exhausted';self.finished=True;self.save()
        return self.result()
    def result(self):
        return dict(engine_version=VERSION,mode=self.mode,attempts=self.attempts,budget=self.budget,
          stop_reason=self.stop_reason,events=self.events,feasible_candidates=self.feasible,
          selected_output=self.selected_output,
          cost_by_phase={phase:self.phase_cost(phase) for phase in ('pre_return','post_return')},
          nodes={str(k):asdict(v) for k,v in self.nodes.items()},elapsed_seconds=self.elapsed_before+time.perf_counter()-self.started,
          solver_counters=getattr(self.backend,'counters',None),finished=self.finished)
    def phase_cost(self,phase):
        events=[e for e in self.events if e.get('phase')==phase]
        root=self.nodes[0].diagnosis if phase=='pre_return' else {}
        return dict(attempts=len(events),
          generation_seconds=sum(e.get('generation_seconds',0) for e in events),
          diagnostic_seconds=root.get('seconds',0)+sum(e.get('diagnosis',{}).get('seconds',0) for e in events),
          solver_calls=root.get('solver_calls',0)+sum(e.get('diagnosis',{}).get('solver_calls',0) for e in events),
          prompt_tokens_known=sum((e.get('usage') or {}).get('prompt_tokens',0) for e in events),
          completion_tokens_known=sum((e.get('usage') or {}).get('completion_tokens',0) for e in events),
          attempts_without_usage=sum(not isinstance(e.get('usage'),dict) for e in events),
          historical_opportunities=sum(e.get('credit',{}).get('historical_opportunity',False) for e in events))
    def save(self):
        if not self.checkpoint:return
        self.checkpoint.parent.mkdir(parents=True,exist_ok=True)
        data=dict(version=VERSION,identity=self.identity,task_hash=digest(self.task),mode=self.mode,budget=self.budget,
          attempts=self.attempts,next_id=self.next_id,nodes={str(k):asdict(v) for k,v in self.nodes.items()},
          events=self.events,feasible=self.feasible,selected_output=self.selected_output,finished=self.finished,stop_reason=self.stop_reason,
          elapsed_seconds=self.elapsed_before+time.perf_counter()-self.started,pending_request=self.pending_request)
        data['solver_counters']=getattr(self.backend,'counters',None)
        tmp=self.checkpoint.with_suffix('.tmp');tmp.write_text(json_dumps(data), encoding='utf-8');tmp.replace(self.checkpoint)
    def restore(self):
        raw=self.checkpoint.read_text(encoding='utf-8')
        data=json.loads(raw);exact=json_loads(raw)
        # Search bookkeeping uses floats; model/action coefficients retain exact JSON decimals.
        for k,v in data['nodes'].items():v['model']=exact['nodes'][k]['model']
        for i,v in enumerate(data['events']):
            if 'action' in v:v['action']=exact['events'][i]['action']
        for i,v in enumerate(data['feasible']):v['model']=exact['feasible'][i]['model']
        if data['selected_output']:data['selected_output']['model']=exact['selected_output']['model']
        if data['version']!=VERSION or data['identity']!=self.identity or data['task_hash']!=digest(self.task) or data['mode']!=self.mode or data['budget']!=self.budget:raise ValueError('Checkpoint mismatch')
        self.nodes={int(k):Node(**v) for k,v in data['nodes'].items()}
        for key in ('attempts','next_id','events','feasible','selected_output','finished','stop_reason','pending_request'):setattr(self,key,data[key])
        self.elapsed_before=data['elapsed_seconds']
        if data.get('solver_counters') is not None and hasattr(self.backend,'counters'):
            self.backend.counters=data['solver_counters']
