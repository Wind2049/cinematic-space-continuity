#!/usr/bin/env python3
"""Portable, offline storyboard geometry and continuity contract."""
import argparse
import hashlib
import json
import math
import os
import stat
import re
import sys

LIMIT = 1024 * 1024
ROLES = {
    'environment': {'environment'},
    'appearance': {'appearance'},
    'layout': {'layout', 'camera'},
    'storyboard': {'layout', 'camera'},
    'style': {'style'},
    'motion': {'action'},
    'audio': {'sound'},
    'start_frame': {'start_frame'},
    'end_frame': {'end_frame'},
}
FIELDS = set().union(*ROLES.values())
EVIDENCE = {'declared', 'observed', 'design', 'unknown'}
VISIBILITY = {'visible', 'partial', 'occluded', 'offscreen', 'unknown'}
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')

class ContractError(ValueError):
    pass

def need(ok, reason):
    if not ok:
        raise ContractError(reason)

def exact(value, required, optional=()):
    need(isinstance(value, dict) and set(required) <= set(value) <= set(required)|set(optional), 'invalid_record_fields')
    return value

def rows(value, cap=500):
    need(isinstance(value, list) and len(value) <= cap, 'invalid_record_list')
    return value

def ident(x):
    need(isinstance(x, str) and ID.fullmatch(x), 'invalid_identifier')
    return x

def number(x):
    need(type(x) in (int,float) and math.isfinite(x) and abs(x) <= 1e7, 'invalid_number')
    return float(x)

def heading(x):
    x = number(x)
    need(0 <= x < 360, 'invalid_heading')
    return x

def vector(x, n=3):
    need(isinstance(x,list) and len(x)==n, 'invalid_vector')
    return tuple(number(v) for v in x)

def evidence(x):
    need(isinstance(x,str) and x in EVIDENCE,'invalid_evidence')
    return x

def short(x):
    need(isinstance(x,str) and 0 < len(x) <= 500 and bool(x.strip()), 'invalid_text')
    return x

def checksum(x):
    need(isinstance(x,str) and SHA.fullmatch(x),'invalid_digest')
    return x

def canonical(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False,ensure_ascii=False).encode()).hexdigest()

def unique(items):
    out={}
    for item in rows(items):
        need(isinstance(item,dict),'invalid_record')
        key=ident(item.get('id'))
        need(key not in out,'duplicate_identifier')
        out[key]=item
    return out

def add(a,b):return tuple(x+y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def norm(a):return math.sqrt(dot(a,a))
def unit(a):
    n=norm(a)
    need(n>1e-9,'degenerate_direction')
    return tuple(x/n for x in a)

def camera(c):
    exact(c,('position','target','up','horizontal_fov_deg','aspect'))
    pos,tgt,up=vector(c['position']),vector(c['target']),vector(c['up'])
    f=unit(sub(tgt,pos))
    right=unit(cross(f,up))
    vertical=unit(cross(right,f))
    hfov=number(c['horizontal_fov_deg'])
    aspect=number(c['aspect'])
    need(1 <= hfov < 179 and 0.1 < aspect < 10,'invalid_camera_optics')
    return pos,f,right,vertical,math.tan(math.radians(hfov/2)),aspect

def project(c,point):
    pos,f,r,v,half,aspect=c
    delta=sub(point,pos)
    depth=dot(delta,f)
    if depth <= 1e-8:
        return {'inside':False,'reason':'behind_camera'}
    x=dot(delta,r)/depth/half
    y=dot(delta,v)/depth/half*aspect
    return {'inside':abs(x)<=1 and abs(y)<=1,'ndc':[round(x,6),round(y,6)],'depth':round(depth,6)}

def axis_side(axis,cam):
    a,b=axis
    d=sub(b,a)
    signed=(d[0]*(cam[1]-a[1])-d[1]*(cam[0]-a[0]))/norm(d)
    return 0 if abs(signed)<=1e-6 else (1 if signed>0 else -1)

def span(x):
    a,b=vector(x,2)
    need(0<=a<b,'bad_interval')
    return a,b

def validate(data):
    exact(data,('schema','scene','space_review','actors','states','transitions','assets','events','shots'))
    need(data['schema']=='story-continuity/2','invalid_schema')
    scene=exact(data['scene'],('id','revision','units','axes','axis','objects'))
    ident(scene['id'])
    need(type(scene['revision']) is int and scene['revision']>0,'invalid_revision')
    need(scene['units'] in ('meters','relative'),'missing_units')
    need(scene['axes']=={'x':'right','y':'forward','z':'up'},'invalid_world_axes')
    ax=scene['axis']
    need(isinstance(ax,list) and len(ax)==2,'invalid_action_axis')
    axis=tuple(vector(x,2) for x in ax)
    need(norm(sub(*axis))>1e-8,'degenerate_action_axis')
    objects=unique(scene['objects'])
    for obj in objects.values():
        exact(obj,('id','position','dimensions','heading','evidence'))
        vector(obj['position']);heading(obj['heading']);evidence(obj['evidence'])
        need(all(x>0 for x in vector(obj['dimensions'])),'invalid_object_dimensions')
    actors=unique(data['actors'])
    need(bool(actors) and not set(actors).intersection(objects),'actors_or_object_identity_conflict')
    for actor in actors.values():
        exact(actor,('id','height','appearance_version'))
        need(number(actor['height'])>0,'invalid_actor_height')
        ident(actor['appearance_version'])
    states={}
    per_actor={a:[] for a in actors}
    for s in rows(data['states'],2000):
        exact(s,('actor','time','position','body_heading','head_heading','gaze','support','evidence'))
        a=ident(s['actor']);t=number(s['time'])
        need(a in actors and t>=0 and (a,t) not in states,'unknown_or_duplicate_actor_state')
        p=vector(s['position'])
        need(p[2]>=0,'negative_support_height')
        heading(s['body_heading']);heading(s['head_heading']);evidence(s['evidence'])
        need(s['support'] in ('ground','elevated','air','unknown'),'invalid_support')
        need(s['support']!='ground' or p[2]==0,'ground_height_mismatch')
        g=exact(s['gaze'],('kind',),('target',))
        need(g['kind'] in ('actor','point','unknown'),'invalid_gaze_kind')
        if g['kind']=='actor':need(ident(g.get('target')) in actors and g['target']!=a,'invalid_gaze_target')
        elif g['kind']=='point':vector(g.get('target'))
        else:need('target' not in g,'unknown_gaze_has_target')
        states[a,t]=s;per_actor[a].append(t)
    need(all(per_actor.values()),'actor_state_missing')
    for s in states.values():
        if s['gaze']['kind']=='actor':
            need((s['gaze']['target'],number(s['time'])) in states,'gaze_target_state_missing')
    transitions={}
    for tr in rows(data['transitions'],2000):
        exact(tr,('actor','interval','mode','reason'))
        a=ident(tr['actor']);t0,t1=span(tr['interval'])
        key=(a,t0,t1)
        need(a in actors and key not in transitions and (a,t0) in states and (a,t1) in states,'invalid_transition')
        need(tr['mode'] in ('continuous','hold','ellipsis'),'invalid_transition_mode')
        short(tr['reason'])
        if tr['mode']=='hold':
            fields=('position','body_heading','head_heading','gaze','support')
            need(all(states[a,t0][k]==states[a,t1][k] for k in fields),'hold_state_changed')
        transitions[key]=tr
    required={(a,t0,t1) for a,times in per_actor.items() for t0,t1 in zip(sorted(times),sorted(times)[1:])}
    need(set(transitions)==required,'transition_coverage_mismatch')

    assets=unique(data['assets'])
    media_digests=set()
    for ref in assets.values():
        exact(ref,('id','role','version','sha256','subject','allowed','evidence'))
        need(ref['role'] in ROLES,'invalid_asset_role')
        ident(ref['version']);content=checksum(ref['sha256']);evidence(ref['evidence'])
        # One declared byte identity per reference. Multiple permitted purposes
        # can share a single ID; aliases cannot reinterpret the same bytes.
        need(content not in media_digests,'duplicate_reference_content_sha256')
        media_digests.add(content)
        need(ref['subject'] in actors or ref['subject'] in ('scene','global'),'unknown_asset_subject')
        allowed=rows(ref['allowed'],8)
        need(bool(allowed) and all(isinstance(x,str) for x in allowed) and len(set(allowed))==len(allowed) and set(allowed)<=ROLES[ref['role']],'asset_role_conflict')
        if ref['role']=='appearance':
            need(ref['subject'] in actors and ref['version']==actors[ref['subject']]['appearance_version'],'appearance_asset_version_mismatch')

    events=unique(data['events'])
    for e in events.values():
        exact(e,('id','actor','kind','interval','text'))
        need(ident(e['actor']) in actors,'unknown_event_actor')
        need(e['kind'] in ('action','dialogue','sound'),'invalid_event_kind')
        span(e['interval']);short(e['text'])

    shots=rows(data['shots'])
    need(bool(shots),'shots_required')
    shotids=set();prev_end=None;prior_side=None;projection=[];used=set();handoff=[]
    for idx,s in enumerate(shots):
        exact(s,('id','interval','actors','camera_start','camera_end','cut','visibility','events','bindings','background'))
        sid=ident(s['id']);need(sid not in shotids,'duplicate_shot');shotids.add(sid)
        t0,t1=span(s['interval'])
        if prev_end is not None:need(t0==prev_end,'shot_gap_or_overlap')
        else:need(t0==0,'timeline_must_start_zero')
        prev_end=t1
        ca,cb=camera(s['camera_start']),camera(s['camera_end'])
        sa,sb=axis_side(axis,ca[0][:2]),axis_side(axis,cb[0][:2])
        cut=exact(s['cut'],('intent','reason'))
        need(cut['intent'] in ('same_side','reorient','axial'),'invalid_axis_intent')
        need(isinstance(cut['reason'],str) and len(cut['reason'])<=500,'invalid_cut_reason')
        if cut['intent']=='same_side':
            need(sa!=0 and sb==sa and (prior_side is None or prior_side==sa),'axis_crossing_without_reorientation')
        elif cut['intent']=='axial':
            need(sa==0 and sb==0 and bool(cut['reason'].strip()),'axial_camera_not_on_axis_or_unexplained')
        else:
            need(bool(cut['reason'].strip()),'reorientation_unexplained')
        prior_side=sb or None

        cast=rows(s['actors'])
        need(all(isinstance(a,str) and a in actors for a in cast) and len(set(cast))==len(cast),'invalid_shot_cast')
        visual=s['visibility']
        need(isinstance(visual,dict) and set(visual)==set(cast),'visibility_coverage_mismatch')
        for a in cast:
            need((a,t0) in states and (a,t1) in states,'missing_shot_boundary_state')
            for (owner,ta,tb),tr in transitions.items():
                if owner==a and ta<t1 and tb>t0:
                    need(tr['mode']!='ellipsis','ellipsis_inside_shot')
            vs=exact(visual[a],('state','evidence'),('reason',))
            need(vs['state'] in VISIBILITY,'invalid_visibility')
            evidence(vs['evidence'])
            if vs['evidence']=='observed':
                need(all(states[a,t]['evidence']!='unknown' for t in (t0,t1)),'observed_visibility_uses_unknown_state')
            if vs['state'] in ('partial','occluded','offscreen') or vs['evidence']=='unknown':short(vs.get('reason'))
            need((vs['state']=='unknown')==(vs['evidence']=='unknown') or vs['state'] in ('partial','occluded','offscreen'),'unknown_visibility_inconsistent')
            notes=[]
            for when,cam in ((t0,ca),(t1,cb)):
                st=states[a,when]
                p=vector(st['position'])
                waist=add(p,(0,0,number(actors[a]['height'])/2))
                sample={'time':when,'root':project(cam,p),'center_proxy':project(cam,waist)}
                g=st['gaze']
                if g['kind']!='unknown':
                    dest=(vector(states[g['target'],when]['position']) if g['kind']=='actor' else vector(g['target']))
                    delta=sub(dest,p)
                    if norm(delta[:2])>1e-8:
                        target_deg=math.degrees(math.atan2(delta[1],delta[0]))%360
                        sample['gaze_planar_head_difference_deg']=round((target_deg-number(st['head_heading'])+180)%360-180,6)
                notes.append(sample)
            projection.append({'shot':sid,'actor':a,'proxy_samples':notes,'declared_visibility':vs['state'],'occlusion_verified':False})
        # Every overlapping event is mapped exactly; a cast member may be offscreen.
        mapped=rows(s['events'])
        need(all(isinstance(x,str) and x in events for x in mapped) and len(set(mapped))==len(mapped),'invalid_event_mapping')
        expected={eid for eid,e in events.items() if span(e['interval'])[0]<t1 and span(e['interval'])[1]>t0}
        need(set(mapped)==expected,'event_time_mapping_mismatch')
        for eid in mapped:
            e=events[eid]
            need(e['actor'] in cast,'event_actor_not_in_shot_context')
            used.add(eid)
        bound=rows(s['bindings'])
        pairs=set();slots=set()
        for b in bound:
            exact(b,('asset','use','subject'))
            aid=ident(b['asset'])
            need(aid in assets and b['use'] in FIELDS,'invalid_reference_binding')
            ref=assets[aid]
            need(b['use'] in ref['allowed'] and b['subject']==ref['subject'],'reference_duty_violation')
            need((aid,b['use']) not in pairs,'duplicate_reference_binding');pairs.add((aid,b['use']))
            if b['use'] in ('appearance','start_frame','end_frame','action','camera','sound'):
                slot=(b['use'],b['subject'])
                need(slot not in slots,'conflicting_reference_duty');slots.add(slot)
            if ref['role']=='appearance':need(ref['subject'] in cast,'appearance_subject_outside_context')
            if b['use']=='start_frame':need(idx==0,'start_frame_not_at_opening')
            if b['use']=='end_frame':need(idx==len(shots)-1,'end_frame_not_at_end')
        anchor_ids=set()
        for bg in rows(s['background']):
            exact(bg,('anchor','depth','state','evidence'))
            aid=ident(bg['anchor'])
            need(aid in objects,'unknown_background_anchor')
            need(aid not in anchor_ids,'duplicate_background_anchor')
            anchor_ids.add(aid)
            need(bg['depth'] in ('near','middle','far'),'invalid_background_depth')
            need(bg['state'] in VISIBILITY,'invalid_background_visibility');evidence(bg['evidence'])
            need(bg['state']!='unknown' or bg['evidence']=='unknown','unknown_background_inconsistent')
            if bg['evidence']=='observed':
                need(objects[bg['anchor']]['evidence']!='unknown','observed_background_uses_unknown_anchor')
            center=vector(objects[bg['anchor']]['position'])
            projection.append({'shot':sid,'anchor':bg['anchor'],'proxy_samples':[{'time':t0,'center_proxy':project(ca,center)},{'time':t1,'center_proxy':project(cb,center)}],'declared_visibility':bg['state'],'occlusion_verified':False})
        # Preserve the provided complete in-shot state sequence. No interpolation
        # is fabricated between samples. Global event text appears once in the
        # catalogue; each shot receives only an interval slice and ID.
        actor_paths=[]
        for a in cast:
            times=sorted(t for t in per_actor[a] if t0<=t<=t1)
            actor_paths.append({'id':a,'visibility':visual[a],
                                'start_state':states[a,t0],'end_state':states[a,t1],
                                'states':[states[a,t] for t in times],
                                'transitions':[transitions[a,first,last] for first,last in zip(times,times[1:])]})
        def event_clip(eid):
            e=events[eid]
            start,end=span(e['interval'])
            left,right=max(start,t0),min(end,t1)
            return {'event_id':eid,'actor':e['actor'],
                    'absolute_interval':[left,right],
                    'shot_relative_interval':[left-t0,right-t0],
                    'event_relative_interval':[left-start,right-start],
                    'begins_event':left==start,'continues_from_previous':left>start,
                    'continues_to_next':right<end,'ends_event':right==end}
        handoff.append({'shot':sid,'interval':[t0,t1],
                        'camera':{'start':s['camera_start'],'end':s['camera_end'],'axis_side_start':sa,'axis_side_end':sb,
                                  'axis_intent':cut['intent']},
                        'picture':{'background':s['background'],'actors':actor_paths},
                        'action':[event_clip(eid) for eid in mapped if events[eid]['kind']=='action'],
                        'dialogue':[event_clip(eid) for eid in mapped if events[eid]['kind']=='dialogue'],
                        'sound':[event_clip(eid) for eid in mapped if events[eid]['kind']=='sound'],
                        'reference_duties':[{'asset':b['asset'],'use':b['use'],'subject':b['subject'],
                            'version':assets[b['asset']]['version'],'sha256':assets[b['asset']]['sha256'],
                            'source_role':assets[b['asset']]['role']} for b in bound]})
    need(used==set(events) and all(span(e['interval'])[1]<=prev_end for e in events.values()),'uncovered_event_time')
    review=exact(data['space_review'],('status','space_sha256'),('evidence',))
    need(review['status'] in ('pending','reviewed'),'invalid_review_status')
    space_sha=canonical({k:data[k] for k in ('scene','actors','states','transitions')})
    need(checksum(review['space_sha256'])==space_sha,'stale_space_review')
    if review['status']=='reviewed':short(review.get('evidence'))
    else:need('evidence' not in review,'pending_review_has_evidence')
    return {'status':'STRUCTURE_VALID','space_sha256':space_sha,
            'shot_plan_sha256':canonical(data['shots']),'review_status':review['status'],
            'review_claim_authenticated':False,'handoff_requires_external_review':True,
            'shots':len(shots),'events':len(events),'projected_anchors':projection,
            'contract_sha256':canonical(data),'handoff_draft':handoff,
            'event_catalog':list(events.values()),'event_text_policy':'single authored event text; clips are continuations, not new performances',
            'asset_order':list(assets),
            'asset_bytes_verified':False,'asset_attachment_verified':False,
            'pixel_or_occlusion_verified':False,'external_effects':False}

def read(path):
    def strict(pairs):
        d={}
        for k,v in pairs:
            need(k not in d,'duplicate_json_member');d[k]=v
        return d
    # Never block on a FIFO without a writer, and never read devices,
    # sockets or symlinks as a contract. Recheck the opened inode.
    flags=os.O_RDONLY|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_NOFOLLOW',0)
    before=os.lstat(path)
    need(stat.S_ISREG(before.st_mode),'input_not_regular_file')
    need(before.st_size<=LIMIT,'input_too_large')
    fd=os.open(path,flags)
    try:
        opened=os.fstat(fd)
        need(stat.S_ISREG(opened.st_mode),'input_not_regular_file')
        def pin(st):return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns
        need(pin(before)==pin(opened),'input_changed_before_read')
        need(opened.st_size<=LIMIT,'input_too_large')
        data=bytearray()
        while len(data)<=LIMIT:
            chunk=os.read(fd,min(65536,LIMIT+1-len(data)))
            if not chunk:break
            data.extend(chunk)
        last=os.fstat(fd)
        after=os.lstat(path)
        need(stat.S_ISREG(after.st_mode) and pin(before)==pin(last)==pin(after) and len(data)==before.st_size,'input_changed_during_read')
        need(len(data)<=LIMIT,'input_too_large')
    finally:
        os.close(fd)
    return json.loads(data.decode('utf8'),object_pairs_hook=strict)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=('validate','digest'))
    p.add_argument('input')
    a=p.parse_args(argv)
    try:
        d=read(a.input)
        if a.command=='digest':
            out={'space_sha256':canonical({k:d[k] for k in ('scene','actors','states','transitions')})}
        else:out=validate(d)
        code=0
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError,OSError) as e:
        out={'status':'BLOCKED','reason':str(e) if isinstance(e,ContractError) else 'invalid_or_unreadable_input','external_effects':False}
        code=2
    print(json.dumps(out,ensure_ascii=True,sort_keys=True,indent=2))
    return code

if __name__=='__main__':sys.exit(main())
