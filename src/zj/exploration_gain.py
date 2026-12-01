"""Fill only positively rewarded exploration attributes to the game's native realm cap.

Build 26559738 rewrote IncreaseInteractAttributeValueCore completely (new stack
frame, register allocation and cap/clamp flow). Rather than patching deep inside
that method with an unverifiable inline contract, this feature now watches the
public attribute getters and, only after a positive gain is observed, fills that
attribute to GetInteractAttributeMaxValue via the game's own setter.

No game memory is patched. Enabling records a snapshot only; no experience is
granted on its own, and the game's own realm cap is never exceeded.
"""
import struct, time
from persistent_transport import birth

ROOT = __import__('pathlib').Path(__file__).parent
FEATURE = 'basic.infinite_exploration_exp'
IDS = (1001, 1002, 1003, 1004, 1005)
POLL_SECONDS = .35

STATE = {'enabled': False, 'pid': None, 'snapshot': {}, 'hits': 0, 'status': 'disabled',
         'error': None, 'last_attribute_id': None, 'last_original_gain': None,
         'last_applied_gain': None, 'next': 0.0}


def _argument(attr):
    return struct.pack('<i', attr)


def _value(session, attr):
    return session.number('player', 'GetInteractAttributeValue', 8, [_argument(attr)], [17])


def _maximum(session, attr):
    return session.number('player', 'GetInteractAttributeMaxValue', 8, [_argument(attr)], [17])


def _values(session):
    return {attr: _value(session, attr) for attr in IDS}


def read(s):
    return {'enabled': STATE['enabled'], 'hits': STATE['hits'],
            'last_attribute_id': STATE['last_attribute_id'],
            'last_original_gain': STATE['last_original_gain'],
            'last_applied_gain': STATE['last_applied_gain'],
            'status': STATE['status'], 'error': STATE['error'],
            'scope': 'positive-gain-triggered fill to native realm cap'}


def configure(session, enabled):
    if type(enabled) is not bool:
        raise ValueError('探索经验开关必须为布尔值')
    if not enabled:
        STATE.update({'enabled': False, 'status': 'disabled', 'snapshot': {}, 'next': 0.0})
        return {'feature': FEATURE, 'enabled': False, 'verified': True, 'restored': True,
                'scope': 'polling stopped; previously gained experience is retained'}
    # Enabling itself grants nothing: take a baseline of the live values.
    snapshot = _values(session)
    STATE.update({'enabled': True, 'pid': session.pid, 'snapshot': snapshot, 'hits': 0,
                  'status': 'watching', 'error': None, 'next': 0.0,
                  'last_attribute_id': None, 'last_original_gain': None,
                  'last_applied_gain': None})
    return {'feature': FEATURE, 'enabled': True, 'verified': True, 'baseline': snapshot,
            'scope': 'fills an attribute to the native realm cap only after a positive gain; no memory patch'}


def tick(pid):
    if not STATE['enabled'] or STATE['pid'] != pid or time.monotonic() < STATE['next']:
        return
    STATE['next'] = time.monotonic() + POLL_SECONDS
    session = None
    try:
        from live_core import CoreSession
        session = CoreSession(pid)
        current = _values(session)
        for attr in IDS:
            value = current[attr]
            previous = STATE['snapshot'].get(attr, value)
            STATE['snapshot'][attr] = value
            if value <= previous:
                continue  # no positive gain observed for this attribute
            cap = _maximum(session, attr)
            if not isinstance(cap, int) or cap <= value:
                continue  # already at the game's own realm cap
            session.invoke('player', 'SetInteractAttributeValue', [17, 8],
                           [_argument(attr), struct.pack('<i', cap)])
            after = _value(session, attr)
            if after != cap:
                raise RuntimeError('探索属性补满读回未确认：%s %s -> %s (cap %s)' % (attr, value, after, cap))
            STATE['snapshot'][attr] = after
            STATE['hits'] += 1
            STATE['last_attribute_id'] = attr
            STATE['last_original_gain'] = value
            STATE['last_applied_gain'] = after
            STATE['status'] = 'watching'
    except Exception as error:
        STATE.update({'enabled': False, 'status': 'error', 'error': str(error)})
    finally:
        if session:
            session.close()


def close_all():
    STATE.update({'enabled': False, 'status': 'disabled', 'snapshot': {}, 'next': 0.0})
