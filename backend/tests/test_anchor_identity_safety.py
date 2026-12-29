import ifcopenshell
import ifcopenshell.api

from app.core.anchor_drafting import catalog, schedule_to_rules
from test_anchor_drafting import room_source, LEVELS


def test_ifc_guid_duplicate_in_non_drawable_room_blocks_drawable_anchor():
    source = ifcopenshell.file.from_string(room_source().decode())
    existing = source.by_type('IfcSpace')[0]
    duplicate = ifcopenshell.api.run('root.create_entity', source, ifc_class='IfcSpace', name='unrepresented')
    duplicate.GlobalId = existing.GlobalId
    result = catalog('fixture.ifc', source.to_string().encode(), LEVELS)
    assert existing.GlobalId not in {a['guid'] for a in result['anchors']}
    assert any(o['reason'] == 'ambiguous_guid' and o['guid'] == existing.GlobalId for o in result['omitted'])


def test_schedule_name_guid_collision_does_not_select_arbitrary_anchor():
    c = catalog('fixture.ifc', room_source(), LEVELS)
    first, second = c['anchors']
    first['name'] = second['guid']
    rows = ('level,room,discipline,symbol,template,quantity,source_ref\n'
            f"N1,{second['guid']},electricidad,DEV,ONE,1,List\n"
            f"N1,{first['guid']},electricidad,DEV,ONE,1,List\n").encode()
    t = {'project':'Demo','revision':'A','scale':50,'paper':'A3',
         'symbols':{'DEV':[{'kind':'circle','center':[0,0],'radius':.1}]},
         'templates':{'ONE':[{'offset_m':[0,0],'rotation_deg':0}]}}
    result = schedule_to_rules(c, rows, t)
    assert result['proposed'] == 1
    assert result['schedule_blockers'][0]['reason'] == 'room_not_unique_or_missing'
    assert result['resolved_rows'][0]['anchor_id'] == first['anchor_id']
