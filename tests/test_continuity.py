import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import continuity as c
from examples.make_fixture import sample

class Contract(unittest.TestCase):
    def setUp(self):self.d=sample()
    def ok(self):return c.validate(self.d)
    def resign(self):
        self.d['space_review']['space_sha256']=c.canonical({k:self.d[k] for k in ('scene','actors','states','transitions')})
    def bad(self,reason):
        with self.assertRaisesRegex(c.ContractError,reason):self.ok()
    def test_valid(self):
        r=self.ok();self.assertEqual(r['shots'],2);self.assertEqual(r['events'],2)
        self.assertFalse(r['pixel_or_occlusion_verified']);self.assertFalse(r['review_claim_authenticated'])
        self.assertTrue(r['handoff_requires_external_review']);self.assertFalse(r['external_effects'])
    def test_axis_cross(self):
        self.d['shots'][1]['camera_start']['position'][1]=5;self.bad('axis_crossing')
    def test_explicit_reorientation(self):
        for k in ('camera_start','camera_end'):self.d['shots'][1][k]['position'][1]=5
        self.d['shots'][1]['cut']={'intent':'reorient','reason':'Intended reverse view after spatial bridge.'}
        self.assertEqual(self.ok()['status'],'STRUCTURE_VALID')
    def test_unsupported_reorientation(self):
        self.d['shots'][1]['cut']={'intent':'reorient','reason':''};self.bad('reorientation_unexplained')
    def test_axial_explanation(self):
        self.d['shots'][0]['cut']={'intent':'axial','reason':'An axis shot.'};self.bad('axial_camera')
    def test_invalid_optics(self):
        self.d['shots'][0]['camera_start']['up']=[0,0,0];self.bad('degenerate_direction')
    def test_no_jump(self):
        self.d['transitions'][0]['mode']='ellipsis';self.resign();self.bad('ellipsis_inside_shot')
    def test_hold_must_hold(self):
        self.d['transitions'][0]['mode']='hold';self.resign();self.bad('hold_state_changed')
    def test_transition_required(self):
        self.d['transitions'].pop();self.resign();self.bad('transition_coverage')
    def test_actor_boundary_required(self):
        self.d['shots'][0]['interval']=[0,1];self.bad('missing_shot_boundary_state')
    def test_dialogue_mapped(self):
        self.d['shots'][1]['events']=[];self.bad('event_time_mapping')
    def test_no_duplicate_cast(self):
        self.d['shots'][0]['actors'].append('host');self.bad('invalid_shot_cast')
    def test_no_overlap(self):
        self.d['shots'][1]['interval']=[1,4];self.bad('shot_gap_or_overlap')
    def test_no_event_beyond(self):
        self.d['events'][1]['interval']=[2,5];self.bad('uncovered_event_time')
    def test_role_only(self):
        self.d['shots'][0]['bindings'][0]['use']='appearance';self.bad('reference_duty_violation')
    def test_no_storyboard_as_frames(self):
        self.d['assets'][0]['allowed'].append('start_frame');self.bad('asset_role_conflict')
    def test_role_version(self):
        self.d['assets'][1]['version']='v2';self.bad('appearance_asset_version_mismatch')
    def test_immutable_space_review(self):
        self.d['scene']['objects'][0]['position'][0]+=1;self.bad('stale_space_review')
    def test_camera_separate_digest(self):
        old=self.ok();self.d['shots'][0]['camera_start']['horizontal_fov_deg']=70
        new=self.ok();self.assertEqual(old['space_sha256'],new['space_sha256']);self.assertNotEqual(old['shot_plan_sha256'],new['shot_plan_sha256'])
    def test_review_claim_not_auth(self):
        self.d['space_review'].update(status='reviewed',evidence='Synthetic evidence ID')
        self.assertFalse(self.ok()['review_claim_authenticated'])
    def test_unknown_gaze(self):
        self.d['states'][0]['gaze']={'kind':'unknown','target':'host'};self.resign();self.bad('unknown_gaze_has_target')
    def test_unknown_occlusion(self):
        self.d['shots'][0]['visibility']['visitor']={'state':'occluded','evidence':'unknown'}
        self.bad('invalid_text')
    def test_occlusion_is_never_proven(self):
        self.d['shots'][0]['visibility']['visitor']={'state':'occluded','evidence':'observed','reason':'Observed behind a wall in source'}
        r=self.ok();self.assertFalse(r['projected_anchors'][0]['occlusion_verified'])
    def test_background_anchored(self):
        self.d['shots'][0]['background'][0]['anchor']='imaginary';self.bad('unknown_background_anchor')
    def test_camera_behind_point(self):
        cam=c.camera(self.d['shots'][0]['camera_start'])
        self.assertEqual(c.project(cam,(2,-8,1.6))['reason'],'behind_camera')
    def test_bad_height(self):
        self.d['states'][0]['position'][2]=1;self.resign();self.bad('ground_height_mismatch')
    def test_nonfinite(self):
        self.d['shots'][0]['camera_start']['horizontal_fov_deg']=float('nan');self.bad('invalid_number')
    def test_no_cross_actor_state(self):
        self.d['states'][0]['gaze']['target']='ghost';self.resign();self.bad('invalid_gaze_target')
    def test_fixture_cli(self):
        here=Path(__file__).resolve().parents[1]
        r=subprocess.run([sys.executable,'-B',str(here/'continuity.py'),'validate',str(here/'examples/two-shot.json')],capture_output=True,text=True,timeout=10)
        self.assertEqual(r.returncode,0);self.assertEqual(json.loads(r.stdout)['status'],'STRUCTURE_VALID')
    def test_digest_alias_cannot_reinterpret_storyboard_as_frame(self):
        ref=self.d['assets'][0].copy()
        ref.update(id='false-opening',role='start_frame',allowed=['start_frame'])
        self.d['assets'].append(ref)
        self.d['shots'][0]['bindings'].append({'asset':'false-opening','use':'start_frame','subject':'scene'})
        self.bad('duplicate_reference_content_sha256')
    def test_digest_alias_duplicate_and_subject(self):
        ref=copy.deepcopy(self.d['assets'][1]);ref.update(id='host-alias',subject='host')
        self.d['assets'].append(ref)
        self.bad('duplicate_reference_content_sha256')
    def test_single_reference_multiple_allowed_duties(self):
        self.d['shots'][0]['bindings'].append({'asset':'geometry','use':'camera','subject':'scene'})
        self.assertEqual(self.ok()['status'],'STRUCTURE_VALID')
    def test_interior_states_and_transitions_preserved(self):
        for a in ('visitor','host'):
            state=copy.deepcopy(next(x for x in self.d['states'] if x['actor']==a and x['time']==0))
            state['time']=1
            if a=='visitor':state['position']=[0.5,0,0]
            self.d['states'].append(state)
            old=next(x for x in self.d['transitions'] if x['actor']==a and x['interval']==[0,2])
            self.d['transitions'].remove(old)
            for interval in ([0,1],[1,2]):
                replacement=copy.deepcopy(old);replacement['interval']=interval;self.d['transitions'].append(replacement)
        self.resign()
        actor=self.ok()['handoff_draft'][0]['picture']['actors'][0]
        self.assertEqual([x['time'] for x in actor['states']],[0,1,2])
        self.assertEqual(actor['states'][1]['position'],[0.5,0,0])
        self.assertEqual([x['interval'] for x in actor['transitions']],[[0,1],[1,2]])
    def test_spanning_dialogue_is_single_text_with_clips(self):
        self.d['events'][1]['interval']=[1,3]
        self.d['shots'][0]['events'].append('greeting')
        report=self.ok();a,b=[shot['dialogue'][0] for shot in report['handoff_draft']]
        self.assertEqual(a['event_id'],b['event_id'])
        self.assertEqual(a['absolute_interval'],[1,2]);self.assertEqual(b['absolute_interval'],[2,3])
        self.assertEqual(a['shot_relative_interval'],[1,2]);self.assertEqual(b['shot_relative_interval'],[0,1])
        self.assertEqual(a['event_relative_interval'],[0,1]);self.assertEqual(b['event_relative_interval'],[1,2])
        self.assertTrue(a['begins_event'] and a['continues_to_next'] and b['continues_from_previous'] and b['ends_event'])
        self.assertNotIn('text',a);self.assertNotIn('text',b)
        self.assertEqual([x['text'] for x in report['event_catalog'] if x['id']=='greeting'],['Welcome in.'])
        self.assertEqual(json.dumps(report).count('Welcome in.'),1)
    def test_duplicate_anchor_conflict_and_exact_alias(self):
        original=self.d['shots'][0]['background'][0]
        self.d['shots'][0]['background'].append(dict(original,depth='near',state='visible',evidence='design'))
        self.bad('duplicate_background_anchor')
        self.d['shots'][0]['background'][-1]=dict(original)
        self.bad('duplicate_background_anchor')
    def test_fifo_cli_no_writer_returns(self):
        here=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            fifo=Path(tmp)/'private-fifo';os.mkfifo(fifo)
            r=subprocess.run([sys.executable,'-B',str(here/'continuity.py'),'validate',str(fifo)],capture_output=True,text=True,timeout=2)
            self.assertEqual(r.returncode,2);self.assertEqual(json.loads(r.stdout)['reason'],'input_not_regular_file')
            self.assertNotIn(tmp,r.stdout+r.stderr)
    def test_symlink_cli_rejected(self):
        here=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            link=Path(tmp)/'link';link.symlink_to(here/'examples/two-shot.json')
            r=subprocess.run([sys.executable,'-B',str(here/'continuity.py'),'validate',str(link)],capture_output=True,text=True,timeout=2)
            self.assertEqual(r.returncode,2);self.assertEqual(json.loads(r.stdout)['reason'],'input_not_regular_file')
    def test_oversized_cli_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'big';p.write_bytes(b'x'*(c.LIMIT+1))
            with self.assertRaisesRegex(c.ContractError,'input_too_large'):c.read(p)
    def test_r1_contract_rejected_not_silently_reinterpreted(self):
        self.d['schema']='story-continuity/1';self.bad('invalid_schema')
    def test_duplicate_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'input.json';p.write_text('{"schema":"x","schema":"y"}')
            with self.assertRaisesRegex(c.ContractError,'duplicate_json_member'):c.read(p)

if __name__=='__main__':unittest.main()
