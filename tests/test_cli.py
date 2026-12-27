import copy
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/'.agents/skills/finite-state-workflow-audit/scripts/audit.py'
PASS=json.loads((ROOT/'examples/editor-pass.json').read_text())
FAIL=json.loads((ROOT/'examples/editor-findings.json').read_text())


def e(a,event,b): return {"from":a,"event":event,"to":b}


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'workflow.json'
        self.doc=copy.deepcopy(PASS)

    def run_case(self, code=None, raw=None):
        self.path.write_bytes(raw if raw is not None else json.dumps(self.doc).encode())
        before=hashlib.sha256(self.path.read_bytes()).digest()
        p=subprocess.run([sys.executable,str(CLI),str(self.path)],capture_output=True,text=True,timeout=8)
        self.assertEqual(p.stderr,'')
        if code is not None: self.assertEqual(p.returncode,code,p.stdout+p.stderr)
        self.assertEqual(before,hashlib.sha256(self.path.read_bytes()).digest())
        return json.loads(p.stdout),p.returncode

    def test_pass_cycle_with_exit(self):
        r,_=self.run_case(0)
        self.assertEqual((r['status'],r['reachable_count'],r['reachable_terminal_count']),('NO_FINDINGS',3,1))
        self.assertIn('not all-path liveness',r['scope'])

    def test_fail_sample_exact_sets(self):
        self.doc=copy.deepcopy(FAIL)
        r,_=self.run_case(1)
        self.assertEqual(r['unreachable_state_rows'],[7,8])
        self.assertEqual(r['unreachable_terminal_rows'],[8])
        self.assertEqual(r['reachable_nonterminal_dead_end_rows'],[4])
        self.assertEqual(r['no_terminal_path_state_rows'],[4,5,6])
        self.assertEqual(r['reachable_no_terminal_path_rows'],[4,5,6])
        self.assertEqual(r['dead_end_witnesses']['paths'][0]['transition_row_prefix'],[4])
        self.assertEqual(r['no_terminal_path_witnesses']['paths'][2]['transition_row_prefix'],[1,5,6])

    def test_single_initial_terminal_pass(self):
        self.doc.update(states=['saved'],initial='saved',terminals=['saved'],transitions=[])
        r,_=self.run_case(0); self.assertEqual(r['reachable_terminal_count'],1)

    def test_initial_dead_end_empty_witness(self):
        self.doc['transitions']=[]
        r,_=self.run_case(1)
        self.assertEqual(r['dead_end_witnesses']['paths'],[{'state_row':1,'shortest_path_length':0,'transition_row_prefix':[],'prefix_truncated':False}])

    def test_unreachable_nonterminal_can_finish(self):
        self.doc['states'].append('other')
        self.doc['transitions'].append(e('other','finish','saved'))
        r,_=self.run_case(1); self.assertEqual(r['unreachable_state_rows'],[4]); self.assertEqual(r['no_terminal_path_state_rows'],[])

    def test_unreachable_nonterminal_cannot_finish(self):
        self.doc['states'].append('other')
        r,_=self.run_case(1); self.assertEqual(r['no_terminal_path_state_rows'],[4]); self.assertEqual(r['reachable_no_terminal_path_rows'],[])

    def test_unreachable_terminal_not_stranded(self):
        self.doc['states'].append('archived'); self.doc['terminals'].append('archived')
        r,_=self.run_case(1); self.assertEqual(r['unreachable_terminal_rows'],[4]); self.assertEqual(r['no_terminal_path_state_rows'],[])

    def test_multiple_reachable_terminals(self):
        self.doc['states'].append('discarded'); self.doc['terminals'].append('discarded')
        self.doc['transitions'].append(e('draft','discard','discarded'))
        r,_=self.run_case(0); self.assertEqual(r['reachable_terminal_count'],2)

    def test_loop_no_exit_not_dead_end(self):
        self.doc['transitions'].pop()
        r,_=self.run_case(1); self.assertEqual(r['no_terminal_path_state_rows'],[1,2]); self.assertEqual(r['reachable_nonterminal_dead_end_rows'],[])

    def test_self_loop_nonterminal(self):
        self.doc['transitions']=[e('draft','repeat','draft')]
        r,_=self.run_case(1); self.assertEqual(r['reachable_no_terminal_path_rows'],[1]); self.assertEqual(r['reachable_nonterminal_dead_end_rows'],[])

    def test_parallel_events_same_destination_ok(self):
        self.doc['transitions'].append(e('draft','alternate-preview','preview'))
        self.run_case(0)

    def test_same_event_distinct_origin_ok(self):
        self.doc['transitions'].append(e('draft','save','saved'))
        self.run_case(0)

    def test_shortest_tiebreak_input_row(self):
        self.doc['states']+=['a','b','c']
        self.doc['transitions'] += [e('draft','b','b'),e('draft','a','a'),e('a','c','c'),e('b','c','c')]
        r,_=self.run_case(1)
        self.assertEqual(r['dead_end_witnesses']['paths'][0]['transition_row_prefix'],[4,7])

    def test_shortest_not_first_longer_path(self):
        self.doc['states']+=['a','b','c']
        self.doc['transitions'] += [e('draft','a','a'),e('a','b','b'),e('b','c','c'),e('draft','c','c')]
        r,_=self.run_case(1)
        self.assertEqual(r['dead_end_witnesses']['paths'][0]['transition_row_prefix'],[7])

    def test_witness_edge_cap(self):
        nodes=['n'+str(i) for i in range(25)]
        self.doc.update(states=nodes+['saved'],initial=nodes[0],terminals=['saved'],transitions=[e(a,'next',b) for a,b in zip(nodes,nodes[1:])])
        r,_=self.run_case(1); w=r['dead_end_witnesses']['paths'][0]
        self.assertEqual(w['shortest_path_length'],24); self.assertEqual(w['transition_row_prefix'],list(range(1,21))); self.assertTrue(w['prefix_truncated'])

    def test_witness_count_cap_and_complete_findings(self):
        nodes=['n'+str(i) for i in range(15)]
        self.doc.update(states=['start','end']+nodes,initial='start',terminals=['end'],transitions=[e('start','finish','end')]+[e('start',n,n) for n in nodes])
        r,_=self.run_case(1); self.assertEqual(r['reachable_nonterminal_dead_end_rows'],list(range(3,18)))
        self.assertEqual((r['dead_end_witnesses']['reported'],r['dead_end_witnesses']['omitted']),(10,5))

    def test_terminal_edges_invalid(self):
        self.doc['transitions'].append(e('saved','edit','draft')); self.run_case(2)

    def test_terminal_self_loop_invalid(self):
        self.doc['transitions'].append(e('saved','stay','saved')); self.run_case(2)

    def test_duplicate_state_invalid(self):
        self.doc['states'].append('draft'); self.run_case(2)

    def test_duplicate_terminal_invalid(self):
        self.doc['terminals'].append('saved'); self.run_case(2)

    def test_duplicate_edge_invalid(self):
        self.doc['transitions'].append(self.doc['transitions'][0]); self.run_case(2)

    def test_ambiguous_event_invalid(self):
        self.doc['transitions'].append(e('draft','preview','saved')); self.run_case(2)

    def test_unknown_source_invalid(self):
        self.doc['transitions'].append(e('unknown','x','saved')); self.run_case(2)

    def test_unknown_destination_invalid(self):
        self.doc['transitions'].append(e('draft','x','unknown')); self.run_case(2)

    def test_unknown_initial_invalid(self):
        self.doc['initial']='unknown'; self.run_case(2)

    def test_unknown_terminal_invalid(self):
        self.doc['terminals']=['unknown']; self.run_case(2)

    def test_empty_states_invalid(self):
        self.doc['states']=[]; self.run_case(2)

    def test_empty_terminals_invalid(self):
        self.doc['terminals']=[]; self.run_case(2)

    def test_extra_fields_invalid(self):
        self.doc['transitions'][0]['guard']='something'; self.run_case(2)

    def test_missing_fields_invalid(self):
        del self.doc['transitions'][0]['event']; self.run_case(2)

    def test_wrong_type_invalid(self):
        self.doc['transitions'][0]['event']=1; self.run_case(2)

    def test_case_exact(self):
        self.doc['initial']='Draft'; self.run_case(2)

    def test_unicode_whitespace_invalid(self):
        self.doc['transitions'][0]['event']='x\u00a0y'; self.run_case(2)

    def test_unicode_surrogate_invalid(self):
        self.doc['transitions'][0]['event']='\ud800'; self.run_case(2)

    def test_state_bound_invalid(self):
        self.doc['states']=['n'+str(i) for i in range(5001)]; self.run_case(2)

    def test_edge_bound_invalid(self):
        self.doc['transitions']=[e('draft',str(i),'saved') for i in range(20001)]; self.run_case(2)

    def test_byte_bound_invalid(self):
        self.run_case(2,raw=b' '*2000001)

    def test_invalid_json(self):
        self.run_case(2,raw=b'{')

    def test_duplicate_json_key(self):
        self.run_case(2,raw=b'{"schema":"x","schema":"y"}')

    def test_nonfinite_json(self):
        self.run_case(2,raw=b'{"schema":NaN}')

    def test_invalid_utf8(self):
        self.run_case(2,raw=b'\xff')

    def test_unknown_schema(self):
        self.doc['schema']='v2'; self.run_case(2)

    def test_missing_file(self):
        p=subprocess.run([sys.executable,str(CLI),str(self.path)],capture_output=True,text=True,timeout=8)
        self.assertEqual(p.returncode,2); self.assertNotIn(str(self.path),p.stdout+p.stderr)

    def test_symlink_rejected(self):
        self.path.write_text(json.dumps(self.doc)); link=self.path.with_suffix('.link'); link.symlink_to(self.path)
        p=subprocess.run([sys.executable,str(CLI),str(link)],capture_output=True,text=True,timeout=8)
        self.assertEqual(p.returncode,2)

    def test_no_ids_leaked(self):
        self.doc=copy.deepcopy(FAIL); r,_=self.run_case(1)
        serialized=json.dumps(r)
        for name in ('draft','saved','loop-a','obsolete','archived','retry'):
            self.assertNotIn(name,serialized)

    def test_repeat_determinism(self):
        self.doc=copy.deepcopy(FAIL)
        self.assertEqual(self.run_case(1),self.run_case(1))

    def test_random_graphs_against_independent_all_pairs_oracle(self):
        rng=random.Random(1602)
        for trial in range(16):
            n=rng.randint(4,10); names=[f'n{i}' for i in range(n)]
            terminals={n-1} if trial%2 else {n-1,n-2}
            edges=[]
            dist=[[1000]*n for _ in names]
            for i in range(n): dist[i][i]=0
            for i in range(n):
                if i not in terminals:
                    for j in range(n):
                        if rng.random()<0.23:
                            edges.append(e(names[i],f'e{j}',names[j]))
                            dist[i][j]=min(dist[i][j],1)
            rng.shuffle(edges)
            for k in range(n):
                for i in range(n):
                    for j in range(n): dist[i][j]=min(dist[i][j],dist[i][k]+dist[k][j])
            self.doc=dict(schema='workflow-fsm-v1',states=names,initial=names[0],terminals=[names[i] for i in sorted(terminals)],transitions=edges)
            r,code=self.run_case()
            unreachable=[i+1 for i in range(n) if dist[0][i]>=1000]
            stranded=[i+1 for i in range(n) if all(dist[i][j]>=1000 for j in terminals)]
            self.assertEqual(r['unreachable_state_rows'],unreachable)
            self.assertEqual(r['no_terminal_path_state_rows'],stranded)
            self.assertEqual(code,int(bool(unreachable or stranded)))
            for key in ('dead_end_witnesses','no_terminal_path_witnesses'):
                for w in r[key]['paths']:
                    self.assertEqual(w['shortest_path_length'],dist[0][w['state_row']-1])
                    at=names[0]
                    for edge in w['transition_row_prefix']:
                        self.assertEqual(edges[edge-1]['from'],at); at=edges[edge-1]['to']
                    self.assertEqual(at,names[w['state_row']-1])

if __name__=='__main__':
    unittest.main()
