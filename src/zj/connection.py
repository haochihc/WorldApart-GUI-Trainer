"""Refresh runtime metadata for the current process before any gameplay command."""
import json,pathlib,hashlib
from discovery import process_identity
from runtime_probe import validate_build,inspect
from object_probe import inspect_objects

def ensure_reports(pid,progress=None):
    root=pathlib.Path(__file__).parent;fingerprint=validate_build(root,pid);identity=process_identity(pid)
    reports=[]
    for name in ('runtime_probe.json','object_probe.json'):
        try:reports.append(json.loads((root/name).read_text(encoding='utf8')))
        except (OSError,ValueError):reports.append({})
    contract=hashlib.sha256((root/'features.json').read_bytes()+(root/'type_images.json').read_bytes()).hexdigest()
    current=all(x.get('process_identity')==identity and x.get('metadata_sha256')==fingerprint and x.get('interface_contract_sha256')==contract for x in reports)
    if not current:
        if progress:progress('Game process changed; refreshing runtime metadata and object layouts')
        metadata=inspect(pid,progress)
        # A missing optional interface must not reject the entire connection.
        # Each command checks its class/method signature before it writes.
        objects=inspect_objects(pid,progress)
        if process_identity(pid)!=identity:raise RuntimeError('Game restarted during metadata inspection; reconnect')
        for filename,report in [('runtime_probe.json',metadata),('object_probe.json',objects)]:
            report['process_identity']=identity
            report['interface_contract_sha256']=contract
            (root/filename).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
        reports=[metadata,objects]
    elif not reports[1].get('player_and_bag_resolved',False):
        # A failed first scan is not a valid cached connection. Re-read the
        # existing singleton after entering a save; metadata can be reused.
        if progress:progress('Rechecking current save objects')
        objects=inspect_objects(pid,progress)
        if process_identity(pid)!=identity:raise RuntimeError('Game restarted during object inspection; reconnect')
        objects['process_identity']=identity;objects['interface_contract_sha256']=contract
        (root/'object_probe.json').write_text(json.dumps(objects,ensure_ascii=False,indent=2),encoding='utf8')
        reports[1]=objects
    return {'pid':pid,'process_identity':identity,'reports_refreshed':not current,
            'player_and_bag_resolved':reports[1].get('player_and_bag_resolved',False),
            'resolution_stage':reports[1].get('resolution_stage','unknown'),
            'singleton_resolution':reports[1].get('singleton_resolution','unknown')}
