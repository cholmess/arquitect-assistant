"""Three-way merge of IFC models that several people edited at the same time.

Every object of a model (wall, door, room, type, system) is described by its
facets: its geometry, each of its other attributes, and each of its relations.
Facets refer to other objects by GlobalId and to everything else by content, so
two exports of the same model describe the same objects even if the program
renumbered the file. A change is a facet that differs from the common version.

Two changes to different facets are joined. Two different changes to the same
facet are a conflict, and a person has to choose. The joined file is read again
and must describe exactly the expected objects; otherwise nothing is returned.
"""
import hashlib
from collections import defaultdict

import ifcopenshell
import ifcopenshell.guid
import ifcopenshell.util.element
import ifcopenshell.util.placement
import ifcopenshell.util.unit

GEOMETRY = ('ObjectPlacement', 'Representation', 'RepresentationMaps')
# An object that hangs from another one cannot stay when that one is removed.
HOSTING = ('IfcRelVoidsElement', 'IfcRelFillsElement', 'IfcRelAggregates', 'IfcRelNests', 'IfcRelContainedInSpatialStructure')
# An object may belong to several of these at once; joining two is no conflict.
SHARED = ('IfcRelAssignsToGroup', 'IfcRelReferencedInSpatialStructure', 'IfcRelSpaceBoundary', 'IfcRelConnects', 'IfcRelAssociates')
SINGLE = ('IfcRelAssociatesMaterial',)
KEEP_ROOT = ('GlobalId', 'OwnerHistory')
FIELDS = {'Name': 'nombre', 'LongName': 'nombre', 'OverallWidth': 'ancho', 'OverallHeight': 'alto', 'Elevation': 'nivel'}


class InputError(ValueError):
    """Message written for the person who uploaded the model."""


def digest(text):
    return hashlib.blake2b(text.encode('utf-8', 'surrogatepass'), digest_size=12).hexdigest()


class Model:
    def __init__(self, f):
        self.f, self.memo, self.objects = f, {}, {}
        self.styles, self.layers = defaultdict(list), defaultdict(list)
        for style in f.by_type('IfcStyledItem'):
            if style.Item is not None:
                self.styles[style.Item.id()].append(style)
        for layer in f.by_type('IfcPresentationLayerAssignment'):
            for item in layer.AssignedItems or ():
                self.layers[item.id()].append(layer)
        self.placed = defaultdict(list)
        for item in f.by_type('IfcObjectDefinition'):
            if item.GlobalId in self.objects:
                raise InputError('El modelo repite el identificador de dos elementos. Vuelve a exportarlo desde tu programa.')
            self.objects[item.GlobalId] = item
            placement = getattr(item, 'ObjectPlacement', None)
            if placement is not None:
                self.placed[placement.id()].append(item.GlobalId)
        projects = f.by_type('IfcProject')
        if len(projects) != 1:
            raise InputError('El archivo debe contener un solo proyecto IFC.')
        self.project = projects[0].GlobalId
        self.facets = {guid: self._attributes(item) for guid, item in self.objects.items()}
        self.edges, self.hosted = defaultdict(list), defaultdict(set)
        for rel in f.by_type('IfcRelationship'):
            self._relation(rel)
        for (guid, facet, key) in self.edges:
            self.facets[guid][facet] = self.facets[guid].get(facet, frozenset()) | {key}

    # Content, independent of the numbering of the file.
    def value(self, v):
        if isinstance(v, float):
            return f'{round(v, 6) + 0.:.6f}'
        if isinstance(v, (tuple, list)):
            return '[' + ','.join(self.value(x) for x in v) + ']'
        if isinstance(v, ifcopenshell.entity_instance):
            return self.ref(v)
        return repr(v)

    def ref(self, e):
        number = e.id()
        if not number:
            return f'{e.is_a()}({self.value(e[0])})'
        if number in self.memo:
            return self.memo[number]
        if e.is_a('IfcObjectDefinition'):
            text = '@' + e.GlobalId
        elif e.is_a('IfcOwnerHistory'):
            text = 'history'
        elif e.is_a('IfcObjectPlacement') and number in self.placed:
            text = '@place:' + min(self.placed[number])
        elif e.is_a('IfcRepresentationContext'):
            text = context_key(e)
        else:
            text = self.content(e)
        self.memo[number] = text
        return text

    def content(self, e, skip=()):
        rooted = e.is_a('IfcRoot')
        names = [e.attribute_name(i) for i in range(len(e))]
        parts = []
        for i, name in enumerate(names):
            if name in skip or rooted and name in KEEP_ROOT:
                continue
            value = e[i]
            if name in ('HasProperties', 'Quantities') and value:
                parts.append('{' + ','.join(sorted(self.value(x) for x in value)) + '}')
            else:
                parts.append(self.value(value))
        parts += sorted(self.content(s, ('Item',)) for s in self.styles.get(e.id(), ()))
        return digest(e.is_a() + '|'.join(parts))

    def _attributes(self, item):
        facets, geometry = {'class': item.is_a()}, []
        for i in range(len(item)):
            name = item.attribute_name(i)
            if name in KEEP_ROOT or name in ('RepresentationContexts', 'UnitsInContext', 'HasPropertySets'):
                continue
            value = item[i]
            if name == 'ObjectPlacement' and value is not None:
                # Its own position, not a reference to it: other objects hang from this one.
                geometry.append(name + self.content(value))
            elif name in GEOMETRY:
                geometry.append(name + self.value(value))
            else:
                facets[name] = self.value(value)
        if geometry:
            facets['geometry'] = digest('|'.join(geometry))
        if getattr(item, 'HasPropertySets', None):
            for pset in item.HasPropertySets:
                facets['pset:' + str(pset.Name)] = self.content(pset)
        return facets

    def _relation(self, rel):
        relating = related = None
        extra = []
        for i in range(len(rel)):
            name, value = rel.attribute_name(i), rel[i]
            if name in KEEP_ROOT or name in ('Name', 'Description'):
                continue
            items = value if isinstance(value, tuple) else (value,)
            entities = bool(items) and all(isinstance(x, ifcopenshell.entity_instance) for x in items)
            if name.startswith('Relating') and entities and relating is None:
                relating = value
            elif name.startswith('Related') and entities and related is None:
                related = items
            else:
                extra.append(self.value(value))
        if relating is None or related is None:
            return
        kind = rel.is_a()
        definition = isinstance(relating, ifcopenshell.entity_instance) and relating.is_a('IfcPropertyDefinition')
        target = self.content(relating) if definition else self.value(relating)
        host = relating.GlobalId if not definition and isinstance(relating, ifcopenshell.entity_instance) and relating.is_a('IfcObjectDefinition') else None
        if definition:
            facet = f'pset:{relating.Name}'
        elif kind.startswith(SHARED) and kind not in SINGLE:
            facet = f'{kind}:{target}'
        elif kind in HOSTING:
            # A wall in a storey, or in an assembly: one place at a time.
            facet = 'host' if kind not in ('IfcRelVoidsElement', 'IfcRelFillsElement') else kind
        else:
            facet = kind
        key = '|'.join((kind, target, *extra))
        for item in related:
            guid = getattr(item, 'GlobalId', None)
            if guid in self.objects and item.is_a('IfcObjectDefinition'):
                self.edges[(guid, facet, key)].append((rel.id(), rel.GlobalId, host))
                if host and kind in HOSTING:
                    self.hosted[host].add(guid)

    def units(self):
        assignment = self.objects[self.project].UnitsInContext
        return sorted(self.value(u) for u in assignment.Units) if assignment else []

    def contexts(self):
        return {context_key(c): self.content(c, ('Precision', 'ParentContext', 'HasSubContexts')) for c in self.f.by_type('IfcGeometricRepresentationContext')}

    def below(self, guids):
        """These objects and everything that hangs from them."""
        seen, queue = set(), list(guids)
        while queue:
            guid = queue.pop()
            if guid not in seen:
                seen.add(guid)
                queue += self.hosted.get(guid, ())
        return seen

    def hosts(self, guid):
        """Objects that this one needs in order to exist where it is."""
        found = {h for h, members in self.hosted.items() if guid in members} if guid in self.objects else set()
        return found | self.parent(guid)

    def parent(self, guid):
        """The object whose position this one is measured from."""
        placement = getattr(self.objects.get(guid), 'ObjectPlacement', None)
        parent = getattr(placement, 'PlacementRelTo', None)
        owners = self.placed.get(parent.id(), ()) if parent is not None else ()
        return {min(owners)} if owners and guid not in owners else set()


def context_key(c):
    parts = [c.is_a(), str(c.ContextIdentifier), str(c.ContextType)]
    if c.is_a('IfcGeometricRepresentationSubContext'):
        parts += [str(c.TargetView), context_key(c.ParentContext)]
    return 'context:' + '/'.join(parts)


def changes(before, after):
    """{guid: set of facets that differ}; the facet '*' means added or removed."""
    found = {}
    for guid in before.facets.keys() | after.facets.keys():
        a, b = before.facets.get(guid), after.facets.get(guid)
        if a is None or b is None:
            found[guid] = {'*'}
        elif a != b:
            found[guid] = {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}
    return found


class Merge:
    """Changes from base to proposed, applied on top of current."""

    def __init__(self, base, proposed, current, choices=None):
        self.b, self.p, self.c, self.choices = base, proposed, current, choices or {}
        if proposed.f.schema != current.f.schema:
            raise InputError('La propuesta y la versión vigente usan distintas versiones del formato IFC. Exporta la propuesta en la misma.')
        mine, theirs = proposed.contexts(), current.contexts()
        if proposed.units() != current.units() or any(theirs[k] != v for k, v in mine.items() if k in theirs):
            raise InputError('La propuesta cambió las unidades, el origen o el norte del modelo. Parte de la versión vigente y vuelve a subirla.')
        self.mine, self.other = changes(base, proposed), changes(base, current)
        self.conflicts, self.unresolved = {}, []
        self._plan()

    def _conflict(self, guid, kind, facets=()):
        self.conflicts.setdefault(guid, {'guid': guid, 'kind': kind, 'facets': sorted(facets)})
        choice = self.choices.get(guid)
        if choice not in ('proposal', 'current'):
            if guid not in self.unresolved:
                self.unresolved.append(guid)
            return None
        return choice

    def _plan(self):
        b, p, c = self.b, self.p, self.c
        self.remove, self.add, self.modify = set(), set(), {}
        dropped = set()
        for guid, facets in sorted(self.mine.items()):
            inb, inp, inc = guid in b.objects, guid in p.objects, guid in c.objects
            if not inp:
                if inc:
                    self.remove.add(guid)
            elif not inb:
                if not inc:
                    self.add.add(guid)
                else:  # Both added the same object.
                    self.modify[guid] = {k for k in p.facets[guid].keys() | c.facets[guid].keys() if p.facets[guid].get(k) != c.facets[guid].get(k)}
                    if self.modify[guid] and self._conflict(guid, 'both_changed', self.modify[guid]) != 'proposal':
                        self.modify[guid] = set()
            elif inc:
                clash = {k for k in facets & self.other.get(guid, set()) if p.facets[guid].get(k) != c.facets[guid].get(k)}
                self.modify[guid] = set(facets)
                if clash and self._conflict(guid, 'both_changed', clash) != 'proposal':
                    self.modify[guid] -= clash
            elif self._conflict(guid, 'removed_in_current', facets) == 'proposal':
                self.add |= {g for g in p.below([guid]) if g not in c.objects}
        # The proposal removes what somebody else changed, or hung something on, meanwhile.
        for guid in sorted(self.remove):
            touched = self.other.get(guid, set()) - {'*'}
            newcomers = {g for g in c.hosted.get(guid, ()) if g not in self.remove and g not in p.objects}
            kept = {g for g in c.hosted.get(guid, ()) if g in p.objects and not (self.modify.get(g, set()) & {'host', 'IfcRelVoidsElement', 'IfcRelFillsElement'})}
            if touched or newcomers or kept:
                if self._conflict(guid, 'removed_in_proposal', touched) != 'proposal':
                    dropped.add(guid)
                else:
                    self.remove |= newcomers | {g for n in newcomers for g in c.below([n])}
        # Whatever keeps its host keeps what the host carried.
        for guid in dropped:
            self.remove -= b.below([guid])
        # The proposal hangs something on an object that is gone from the current version.
        for guid in sorted(self.add | set(self.modify)):
            needed = p.hosts(guid)
            if guid in self.modify:  # Only what the change itself needs.
                needed = needed - b.hosts(guid) | (p.parent(guid) if 'geometry' in self.modify[guid] else set())
            for host in sorted(needed):
                if host in c.objects or host in self.add:
                    continue
                if host not in b.objects:
                    continue
                if self._conflict(host, 'removed_in_current', ()) == 'proposal':
                    self.add |= {g for g in p.below([host]) if g not in c.objects} | {h for h in self._up(host) if h not in c.objects}
                else:
                    gone = p.below([guid])
                    self.add -= gone
                    self.modify.pop(guid, None)
        # A type or a system stays while somebody still uses it.
        used = defaultdict(set)
        for (guid, _, _), rels in c.edges.items():
            for _, _, host in rels:
                if host:
                    used[host].add(guid)
        for guid in list(self.remove):
            still = {g for g in used[guid] if g not in self.remove and g not in c.hosted.get(guid, ()) and g not in b.objects}
            if still:
                self.remove.discard(guid)
        self.modify = {g: k for g, k in self.modify.items() if k and g not in self.remove}

    def _up(self, guid):
        seen, queue = set(), [guid]
        while queue:
            g = queue.pop()
            if g not in seen:
                seen.add(g)
                queue += self.p.hosts(g)
        return seen

    # Writing into the current file.
    def apply(self):
        if self.unresolved:
            raise InputError('Quedan elementos en conflicto por decidir.')
        f = self.c.f
        self.copied, self.target, self.done, self.old = {}, dict(self.c.objects), set(), []
        histories = f.by_type('IfcOwnerHistory')
        self.history = histories[0] if histories else None
        self.context = {context_key(x): x for x in f.by_type('IfcGeometricRepresentationContext')}
        self.layer = {x.Name: x for x in f.by_type('IfcPresentationLayerAssignment')}
        # Names and values first: the edges of the current model are still intact.
        expected = self._expected()
        for guid in sorted(self.add):
            self._shell(guid)
        for guid in sorted(self.add):
            self._fill(guid)
        for guid, facets in sorted(self.modify.items()):
            self._update(guid, facets)
        batch = {}
        for guid in sorted(self.add | set(self.modify)):
            for facet in sorted(self.p.facets[guid].keys() | self.c.facets.get(guid, {}).keys()):
                if guid in self.modify and facet not in self.modify[guid]:
                    continue
                self._relink(guid, facet, batch)
        for guid in sorted(self.remove):
            self._remove(guid)
        for number in sorted({item.id() for item in self.old}):
            try:
                item = f.by_id(number)
            except RuntimeError:
                continue  # Already removed together with another one.
            ifcopenshell.util.element.remove_deep2(f, item)
        text = f.to_string()
        result = Model(ifcopenshell.file.from_string(text))
        if result.facets != expected:
            raise InputError('No se pudieron unir los dos cambios sin alterar otros elementos. Parte de la versión vigente y vuelve a subir la propuesta.')
        return text

    def _expected(self):
        gone = {'@' + g for g in self.remove}
        added = self._needed()
        facets = {}
        for guid, mine in self.c.facets.items():
            if guid in self.remove:
                continue
            chosen = dict(mine)
            for k in self.modify.get(guid, ()):
                chosen.pop(k, None)
                if k in self.p.facets[guid]:
                    chosen[k] = self.p.facets[guid][k]
            facets[guid] = chosen
        for guid in self.add | added:
            facets[guid] = dict(self.p.facets[guid])
        for guid, mine in facets.items():
            for k, v in list(mine.items()):
                if isinstance(v, frozenset):
                    v = frozenset(x for x in v if x.split('|')[1] not in gone)
                    if v:
                        mine[k] = v
                    else:
                        del mine[k]
        return facets

    def _needed(self):
        """Types and systems that the added relations use and the current version lacks."""
        queue, found = [(g, None) for g in self.add] + list(self.modify.items()), set()
        while queue:
            guid, facets = queue.pop()
            for facet, value in self.p.facets[guid].items():
                if isinstance(value, frozenset) and (facets is None or facet in facets):
                    for key in value:
                        host = key.split('|')[1].removeprefix('@')
                        if host in self.p.objects and host not in self.c.objects and host not in self.add and host not in found:
                            found.add(host)
                            queue.append((host, None))
        self.add |= found
        return found

    def _shell(self, guid):
        source = self.p.objects[guid]
        self.target[guid] = self.c.f.create_entity(source.is_a(), GlobalId=guid)

    def _attributes(self, source, target, only=None):
        for i in range(len(source)):
            name = source.attribute_name(i)
            if name == 'GlobalId' or name in ('RepresentationContexts', 'UnitsInContext'):
                continue
            if only is not None and name not in only:
                continue
            if name == 'OwnerHistory':
                target[i] = self._history(source[i])
            elif name == 'ObjectPlacement':
                self._place(source.GlobalId)
            elif name == 'HasPropertySets' and source[i]:
                target[i] = [self._definition(x) for x in source[i]]
            else:
                target[i] = self._copy(source[i])

    def _fill(self, guid):
        self._attributes(self.p.objects[guid], self.target[guid])

    def _update(self, guid, facets):
        source, target = self.p.objects[guid], self.target[guid]
        if 'class' in facets:
            # The same object as another kind of element: a new entity takes its place everywhere.
            f, fresh = self.c.f, self.c.f.create_entity(source.is_a())
            placement = getattr(target, 'ObjectPlacement', None)
            for i in range(len(fresh)):
                name = fresh.attribute_name(i)
                if name in facets or name not in self.p.facets[guid] and name not in (*KEEP_ROOT, *GEOMETRY):
                    continue
                if hasattr(target, name):
                    fresh[i] = getattr(target, name)
            if placement is not None and hasattr(fresh, 'ObjectPlacement'):
                fresh.ObjectPlacement = placement
            ifcopenshell.util.element.replace_element(target, fresh)
            f.remove(target)
            self.target[guid] = target = fresh
            facets = facets | {k for k in self.p.facets[guid] if not isinstance(self.p.facets[guid][k], frozenset) and self.c.facets[guid].get(k) == self.b.facets.get(guid, {}).get(k)}
        only = {k for k in facets if k != 'class' and not k.startswith('pset:')}
        if 'geometry' in facets:
            self.old += [getattr(target, 'Representation', None)] if getattr(target, 'Representation', None) is not None else []
            only |= set(GEOMETRY)
        if any(k.startswith('pset:') for k in facets) and hasattr(source, 'HasPropertySets'):
            only.add('HasPropertySets')
        self._attributes(source, target, only)

    def _place(self, guid):
        """Position of an object; the ones that hang from it follow."""
        if guid in self.done:
            return self.target[guid].ObjectPlacement
        self.done.add(guid)
        source, target = self.p.objects[guid].ObjectPlacement, self.target[guid]
        if source is None:
            target.ObjectPlacement = None
            return None
        present = target.ObjectPlacement
        alone = present is not None and len(self.c.placed.get(present.id(), ())) <= 1
        if alone and present.is_a() == source.is_a():
            for i in range(len(source)):
                old = present[i]
                present[i] = self._copy(source[i])
                if source.attribute_name(i) == 'RelativePlacement' and old is not None:
                    self.old.append(old)
            return present
        target.ObjectPlacement = self.c.f.create_entity(source.is_a(), *[self._copy(source[i]) for i in range(len(source))])
        return target.ObjectPlacement

    def _history(self, source):
        if self.history is None and source is not None:
            self.history = self._plain(source)
        return self.history

    def _copy(self, v):
        if isinstance(v, tuple):
            return [self._copy(x) for x in v]
        if not isinstance(v, ifcopenshell.entity_instance):
            return v
        if not v.id():
            return self.c.f.create_entity(v.is_a(), self._copy(v[0]))
        if v.is_a('IfcObjectDefinition'):
            return self._object(v.GlobalId)
        if v.is_a('IfcOwnerHistory'):
            return self._history(v)
        if v.is_a('IfcObjectPlacement') and v.id() in self.p.placed:
            owner = min(self.p.placed[v.id()])
            self._object(owner)
            return self._place(owner) if owner in self.add else self.target[owner].ObjectPlacement
        if v.is_a('IfcRepresentationContext'):
            return self._context(v)
        if v.is_a('IfcPropertyDefinition') and v.is_a('IfcRoot'):
            return self._definition(v)
        return self._plain(v)

    def _object(self, guid):
        if guid not in self.target:
            self.add.add(guid)
            self._shell(guid)
            self._fill(guid)
        return self.target[guid]

    def _context(self, v):
        key = context_key(v)
        if key not in self.context:
            self.context[key] = self._plain(v)
            if not v.is_a('IfcGeometricRepresentationSubContext'):
                project = self.target[self.c.project]
                project.RepresentationContexts = [*(project.RepresentationContexts or ()), self.context[key]]
        return self.context[key]

    def _definition(self, v):
        if v.id() not in self.copied:
            try:
                self.c.f.by_guid(v.GlobalId)
                guid = ifcopenshell.guid.new()
            except RuntimeError:
                guid = v.GlobalId
            self.copied[v.id()] = self.c.f.create_entity(v.is_a(), guid, *[self._copy(v[i]) for i in range(1, len(v))])
        return self.copied[v.id()]

    def _plain(self, v):
        if v.id() not in self.copied:
            fresh = self.copied[v.id()] = self.c.f.create_entity(v.is_a(), *[self._copy(v[i]) for i in range(len(v))])
            for style in self.p.styles.get(v.id(), ()):
                self.c.f.create_entity(style.is_a(), fresh, *[self._copy(style[i]) for i in range(1, len(style))])
            for layer in self.p.layers.get(v.id(), ()):
                known = self.layer.get(layer.Name)
                if known is None:
                    self.layer[layer.Name] = self.c.f.create_entity(layer.is_a(), *[[fresh] if layer.attribute_name(i) == 'AssignedItems' else self._copy(layer[i]) for i in range(len(layer))])
                else:
                    known.AssignedItems = [*known.AssignedItems, fresh]
        return self.copied[v.id()]

    def _relink(self, guid, facet, batch):
        before = self.c.facets.get(guid, {}).get(facet)
        after = self.p.facets[guid].get(facet)
        before, after = (x if isinstance(x, frozenset) else frozenset() for x in (before, after))
        for key in sorted(before - after):
            self._unlink(guid, facet, key)
        for key in sorted(after - before):
            source = self.p.f.by_id(self.p.edges[(guid, facet, key)][0][0])
            item = self.target[guid]
            if (source.id(), key) in batch:
                rel, name = batch[(source.id(), key)]
                setattr(rel, name, [*getattr(rel, name), item])
                continue
            values, many = [], None
            for i in range(len(source)):
                name, value = source.attribute_name(i), source[i]
                if name == 'GlobalId':
                    values.append(ifcopenshell.guid.new())
                elif name.startswith('Related') and isinstance(value, ifcopenshell.entity_instance):
                    values.append(item)
                elif name.startswith('Related') and isinstance(value, tuple) and value and all(isinstance(x, ifcopenshell.entity_instance) for x in value):
                    values.append([item])
                    many = name
                else:
                    values.append(self._copy(value))
            rel = self.c.f.create_entity(source.is_a(), *values)
            if many:
                batch[(source.id(), key)] = (rel, many)

    def _unlink(self, guid, facet, key):
        item = self.target[guid]
        for _, relation, _ in self.c.edges.get((guid, facet, key), ()):
            try:
                rel = self.c.f.by_guid(relation)
            except RuntimeError:
                continue  # Already removed with its other end.
            for i in range(len(rel)):
                name, value = rel.attribute_name(i), rel[i]
                if not name.startswith('Related'):
                    continue
                if isinstance(value, tuple) and any(x == item for x in value if isinstance(x, ifcopenshell.entity_instance)):
                    rest = [x for x in value if x != item]
                    if rest:
                        rel[i] = rest
                    else:
                        self._drop_relation(rel)
                    break
                if value == item:
                    self._drop_relation(rel)
                    break

    def _drop_relation(self, rel):
        definition = getattr(rel, 'RelatingPropertyDefinition', None)
        self.c.f.remove(rel)
        if isinstance(definition, ifcopenshell.entity_instance) and definition.id() and not self.c.f.get_total_inverses(definition):
            self.old.append(definition)

    def _remove(self, guid):
        f, item = self.c.f, self.target[guid]
        for facet, value in self.c.facets[guid].items():
            if isinstance(value, frozenset):
                for key in value:
                    self._unlink(guid, facet, key)
        for other in list(f.get_inverse(item)):
            if other.is_a('IfcRelationship'):
                f.remove(other)
        self.old += [x for x in (getattr(item, 'Representation', None), getattr(item, 'ObjectPlacement', None)) if x is not None]
        f.remove(item)


NAMES = {
    'IfcWall': 'Muro', 'IfcCurtainWall': 'Muro cortina', 'IfcDoor': 'Puerta', 'IfcWindow': 'Ventana', 'IfcSlab': 'Losa', 'IfcRoof': 'Cubierta',
    'IfcStair': 'Escalera', 'IfcStairFlight': 'Tramo de escalera', 'IfcRamp': 'Rampa', 'IfcRailing': 'Baranda', 'IfcColumn': 'Pilar', 'IfcBeam': 'Viga', 'IfcMember': 'Perfil',
    'IfcFooting': 'Fundación', 'IfcPile': 'Pilote', 'IfcPlate': 'Plancha', 'IfcCovering': 'Revestimiento', 'IfcSpace': 'Recinto', 'IfcZone': 'Zona', 'IfcBuildingStorey': 'Piso', 'IfcBuilding': 'Edificio',
    'IfcSite': 'Terreno', 'IfcProject': 'Proyecto', 'IfcGrid': 'Ejes', 'IfcOpeningElement': 'Vano', 'IfcFurnishingElement': 'Mueble', 'IfcFurniture': 'Mueble', 'IfcSanitaryTerminal': 'Artefacto sanitario',
    'IfcPipeSegment': 'Tubería', 'IfcPipeFitting': 'Unión de tubería', 'IfcDuctSegment': 'Ducto', 'IfcDuctFitting': 'Unión de ducto', 'IfcOutlet': 'Enchufe', 'IfcLightFixture': 'Luminaria', 'IfcSwitchingDevice': 'Interruptor',
    'IfcElectricDistributionBoard': 'Tablero', 'IfcValve': 'Válvula', 'IfcBoiler': 'Caldera', 'IfcFlowMeter': 'Medidor', 'IfcChimney': 'Chimenea', 'IfcBuildingElementProxy': 'Elemento',
    'IfcCableCarrierSegment': 'Canalización', 'IfcCableCarrierFitting': 'Unión de canalización', 'IfcFan': 'Extractor', 'IfcReinforcingBar': 'Armadura', 'IfcElementAssembly': 'Conjunto',
}


def kind_name(item):
    name = item.is_a()
    while name not in NAMES and name.endswith(('StandardCase', 'ElementedCase')):
        name = name.removesuffix('StandardCase').removesuffix('ElementedCase')
    if name in NAMES:
        return NAMES[name]
    if item.is_a('IfcTypeObject'):
        return 'Tipo'
    if item.is_a('IfcGroup'):
        return 'Sistema'
    return 'Elemento'


def storey_of(item):
    """The storey that holds an element, through its opening, wall or assembly."""
    seen = 0
    while item is not None and seen < 20:
        if item.is_a('IfcBuildingStorey'):
            return item
        seen += 1
        parent = None
        for relation, attribute in (('FillsVoids', 'RelatingOpeningElement'), ('VoidsElements', 'RelatingBuildingElement'), ('ContainedInStructure', 'RelatingStructure'), ('Decomposes', 'RelatingObject'), ('Nests', 'RelatingObject')):
            links = getattr(item, relation, None)
            if links:
                parent = getattr(links[0], attribute, None)
                if parent is not None and (attribute != 'RelatingOpeningElement' or not getattr(item, 'ContainedInStructure', None)):
                    break
        item = parent
    return None


def text(value):
    return ' '.join(str(value or '').split())[:80]


def describe(model, guid):
    item = model.objects[guid]
    storey = storey_of(item)
    name = text(getattr(item, 'LongName', None) or item.Name)
    return {'guid': guid, 'ifc_class': item.is_a(), 'kind': kind_name(item), 'name': name, 'storey': text(storey.Name) if storey is not None and storey != item else '',
            'storey_guid': storey.GlobalId if storey is not None else None}


MAX_MEASURED = 250


def measures(model, guid):
    """Sizes of an element in metres, named as a person would, and its centre. Empty when it has no readable body."""
    item, done = model.objects[guid], model.__dict__.setdefault('measured', {})
    if guid in done or len(done) >= MAX_MEASURED or not getattr(item, 'Representation', None):
        return done.get(guid, ({}, None))
    done[guid] = {}, None
    try:
        import ifcopenshell.geom as geom
        import numpy as np
        import shapely
        settings = geom.settings()
        settings.set('use-world-coords', True)
        shape = geom.create_shape(settings, item)  # kept: its vertices are freed with it
        body = shape.geometry
        v = np.array(body.verts, dtype=float).reshape(-1, 3)
        if not len(v) or not np.isfinite(v).all():
            return done[guid]
        corners = np.array(shapely.minimum_rotated_rectangle(shapely.MultiPoint(v[:, :2])).exterior.coords)
        short, long = sorted(float(np.hypot(*(corners[i + 1] - corners[i]))) for i in (0, 1))
        height = float(np.ptp(v[:, 2]))
    except Exception:  # a shape the kernel cannot build, or one without width
        return done[guid]
    if item.is_a('IfcWall'):
        found = {'largo': long, 'altura': height, 'espesor': short}
    elif item.is_a('IfcDoor') or item.is_a('IfcWindow'):
        found = {'ancho': long, 'alto': height}
    elif item.is_a('IfcSpace'):
        found = {'altura': height}
    elif item.is_a('IfcSlab') or item.is_a('IfcRoof') or item.is_a('IfcCovering'):
        found = {'largo': long, 'ancho': short, 'espesor' if item.is_a('IfcSlab') else 'altura': height}
    else:
        found = {'largo': long, 'ancho': short, 'altura': height}
    done[guid] = found, (v.min(axis=0) + v.max(axis=0)) / 2
    return done[guid]


def metres(value):
    return f'{value:.2f} m'.replace('.', ',')


def shift(delta):
    """A move in words: up and down are what a person notices, and plans do not show it."""
    flat, up = float(sum(delta[:2] ** 2)) ** .5, float(delta[2])
    told = [f'se movió {metres(flat)}'] if flat > .005 or abs(up) <= .005 else []
    if abs(up) > .005:
        told.append(f"{'sube' if up > 0 else 'baja'} {metres(abs(up))}")
    return ' y '.join(told)


def details(before, after, guid, facets, scale):
    """What changed, in words: values when they are short, otherwise only the topic."""
    a, b, found = before.objects[guid], after.objects[guid], []
    for field in sorted(facets):
        if field in FIELDS:
            old, new = getattr(a, field, None), getattr(b, field, None)
            if isinstance(old, float) or isinstance(new, float):
                old, new = (f'{v * scale:.2f} m'.replace('.', ',') if isinstance(v, float) else '' for v in (old, new))
            found.append({'what': FIELDS[field], 'before': text(old), 'after': text(new)})
    if 'geometry' in facets:
        moved = None
        if getattr(a, 'ObjectPlacement', None) is not None and getattr(b, 'ObjectPlacement', None) is not None:
            try:
                p, q = (ifcopenshell.util.placement.get_local_placement(x.ObjectPlacement)[:3, 3] * scale for x in (a, b))
                moved, delta = float(sum((q - p) ** 2)) ** .5, q - p
            except (ValueError, TypeError, AttributeError):
                pass
        same = before.value(getattr(a, 'Representation', None)) == after.value(getattr(b, 'Representation', None))
        if moved and moved > .0005:
            found.append({'what': 'posición', 'before': '', 'after': shift(delta)})
        if not same:
            (old, was), (new, now) = measures(before, guid), measures(after, guid)
            told = {x['what'] for x in found}
            sizes = [{'what': k, 'before': metres(old[k]), 'after': metres(new[k])} for k in new if k in old and abs(new[k] - old[k]) > .005 and k not in told]
            # A room that grows has another centre, but nobody moved it.
            if not sizes and not b.is_a('IfcSpace') and was is not None and now is not None and not told and float(sum((now - was) ** 2)) ** .5 > .005:
                sizes = [{'what': 'posición', 'before': '', 'after': shift(now - was)}]
            found += sizes or [{'what': 'forma', 'before': '', 'after': ''}]
        elif not moved or moved <= .0005:
            found.append({'what': 'posición', 'before': '', 'after': ''})
    if 'host' in facets or 'IfcRelVoidsElement' in facets or 'IfcRelFillsElement' in facets:
        found.append({'what': 'ubicación en el edificio', 'before': '', 'after': ''})
    for facet in sorted(f for f in facets if f.startswith('pset:')):
        found.append({'what': 'propiedades', 'before': '', 'after': text(facet[5:])})
    known = {'geometry', 'host', 'IfcRelVoidsElement', 'IfcRelFillsElement', *FIELDS}
    rest = {f for f in facets if f not in known and not f.startswith('pset:')}
    if 'IfcRelAssociatesMaterial' in rest:
        found.append({'what': 'material', 'before': '', 'after': ''})
    if 'IfcRelDefinesByType' in rest:
        found.append({'what': 'tipo', 'before': '', 'after': ''})
    if rest - {'IfcRelAssociatesMaterial', 'IfcRelDefinesByType'} and not found:
        found.append({'what': 'datos', 'before': '', 'after': ''})
    return found


MAX_LISTED = 2000
CARRIES = ('IfcBeam', 'IfcColumn', 'IfcFooting', 'IfcPile', 'IfcSlab')
MAY_CARRY = ('IfcWall', 'IfcRoof', 'IfcMember', 'IfcPlate', 'IfcStair', 'IfcStairFlight', 'IfcRamp', 'IfcRampFlight')
WORDS_ONLY = {'Name', 'LongName', 'Description', 'Tag', 'ObjectType'}


def carries(item):
    """Whether an element is part of the structure: True, False, or None when the model does not say."""
    link = getattr(item, 'FillsVoids', None) or getattr(item, 'VoidsElements', None)
    if link and not item.is_a('IfcWall'):  # A door, a window or a hole matters as much as what it goes through.
        other = getattr(link[0], 'RelatingOpeningElement', None) or getattr(link[0], 'RelatingBuildingElement', None)
        return carries(other) if other is not None and other != item else False
    try:
        said = [g['LoadBearing'] for g in ifcopenshell.util.element.get_psets(item).values() if isinstance(g.get('LoadBearing'), bool)]
    except (AttributeError, RuntimeError, TypeError):
        said = []
    if said:
        return any(said)
    return True if any(item.is_a(c) for c in CARRIES) else None if any(item.is_a(c) for c in MAY_CARRY) else False


def touches_structure(before, after, guid, facets):
    if facets <= WORDS_ONLY:
        return False
    found = [carries(m.objects[guid]) for m in (before, after) if guid in m.objects]
    return True if True in found else None if None in found else False


def compare(before, after):
    """Readable list of what differs between two versions of a model."""
    found = changes(before, after)
    scale = ifcopenshell.util.unit.calculate_unit_scale(after.f)
    items, count = [], {'added': 0, 'removed': 0, 'modified': 0}
    # A hole is told through the door, window or wall it belongs to.
    for guid, facets in found.items():
        side = after if guid in after.objects else before
        item = side.objects[guid]
        if item.is_a('IfcOpeningElement'):
            fills = {g for g in side.hosted.get(guid, ()) if g in found}
            if fills or any(h in found and h in after.objects and h in before.objects for h in side.hosts(guid)):
                continue
        status = 'modified' if facets != {'*'} else 'added' if guid in after.objects else 'removed'
        count[status] += 1
        if len(items) < MAX_LISTED:
            items.append({**describe(side, guid), 'structure': touches_structure(before, after, guid, facets), 'status': status, 'details': details(before, after, guid, facets, scale) if status == 'modified' else []})
    items.sort(key=lambda x: (x['storey'], x['kind'], x['name'], x['guid']))
    physical = [g for g, e in before.objects.items() if e.is_a('IfcElement')]
    kept = sum(g in after.objects for g in physical)
    return {'counts': count, 'items': items, 'touched': sorted(found), 'elements': len([1 for e in after.objects.values() if e.is_a('IfcElement')]),
            # Programs that give every element a new identity on export cannot be compared.
            'kept_identity': None if not physical else round(kept / len(physical), 3)}


def read(blob):
    try:
        f = ifcopenshell.file.from_string(blob.decode('utf-8', 'replace') if isinstance(blob, bytes) else blob)
    except Exception as exc:
        raise InputError('No se pudo leer el archivo IFC.') from exc
    return Model(f)


def merge(base, proposed, current, choices=None):
    m = Merge(base, proposed, current, choices)
    conflicts = []
    for guid, conflict in sorted(m.conflicts.items()):
        side = next(x for x in (current, proposed, base) if guid in x.objects)
        scale = ifcopenshell.util.unit.calculate_unit_scale(side.f)
        seen = {}
        for name, model in (('proposal', proposed), ('current', current)):
            facets = changes_of(base, model, guid)
            seen[name] = 'removed' if guid not in model.objects else 'added' if guid not in base.objects else details(base, model, guid, facets, scale) if facets else 'same'
        conflicts.append({**describe(side, guid), 'conflict': conflict['kind'], **seen, 'choice': (choices or {}).get(guid)})
    return m, conflicts


def changes_of(before, after, guid):
    a, b = before.facets.get(guid, {}), after.facets.get(guid, {})
    return {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}
