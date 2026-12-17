import os, tempfile, sys
from pathlib import Path
os.environ['SIZOUSE_HOME'] = tempfile.mkdtemp(prefix='szgroups_')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from sizouse.social import SocialStore

def raises(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except ValueError:
        return True
    return False

events = []
s = SocialStore()
s.on_event = lambda user, kind, who="", ref="", text="": events.append((user, kind, who, text))
img = Path(os.environ['SIZOUSE_HOME']) / 'x.png'
Image.new('RGB', (900, 500), (200, 30, 30)).save(img)

# --- oluşturma
g = s.create_group('Sahip', 'Falcon', 'Test grubu')
gid = g['id']
assert g['owner'] == 'sahip' and g['members'] == ['sahip']
assert raises(s.create_group, 'ali', 'falcon')           # aynı ad
assert s.role_of(g, 'sahip') == 'owner'

# --- serbest katılım
assert s.join_group(gid, 'ali') == 'joined'
assert s.join_group(gid, 'ali') == 'member'
assert s.role_of(g, 'ali') == 'member'

# --- onaylı grup
s.update_group(gid, 'sahip', approval=True)
assert raises(s.update_group, gid, 'ali', approval=False)  # üye ayar değiştiremez
assert s.join_group(gid, 'veli') == 'requested'
assert 'veli' in g['requests'] and s.role_of(g, 'veli') == ''
assert any(e[0] == 'sahip' and e[1] == 'group_request' for e in events)
assert raises(s.approve_request, gid, 'ali', 'veli')       # üye onaylayamaz
s.approve_request(gid, 'sahip', 'veli')
assert 'veli' in g['members'] and 'veli' not in g['requests']
assert any(e[0] == 'veli' and e[1] == 'group_accept' for e in events)
assert s.join_group(gid, 'can') == 'requested'
s.cancel_request(gid, 'can'); assert 'can' not in g['requests']
s.join_group(gid, 'can'); s.reject_request(gid, 'sahip', 'can')
assert 'can' not in g['requests'] and 'can' not in g['members']
assert raises(s.reject_request, gid, 'sahip', 'can')       # artık yok

# --- roller
assert raises(s.set_role, gid, 'ali', 'veli', 'mod')       # üye rol veremez
s.set_role(gid, 'sahip', 'ali', 'admin')
assert s.role_of(g, 'ali') == 'admin'
s.set_role(gid, 'ali', 'veli', 'mod')                      # yönetici moderatör atar
assert s.role_of(g, 'veli') == 'mod'
assert raises(s.set_role, gid, 'ali', 'veli', 'admin')     # yönetici, yönetici atayamaz
assert raises(s.set_role, gid, 'ali', 'sahip', 'member')   # kurucu değişmez
assert raises(s.set_role, gid, 'veli', 'ali', 'member')    # moderatör üstüne dokunamaz
s.join_group(gid, 'zeynep'); s.approve_request(gid, 'sahip', 'zeynep')
# zeynep istekten girdi
assert s.role_of(g, 'zeynep') == 'member'

# --- yetkiler
assert s.can(g, 'zeynep', 'chat') and s.can(g, 'zeynep', 'topic')
assert raises(s.set_member_perm, gid, 'zeynep', 'zeynep', 'topic', False)   # kendine veremez
s.set_member_perm(gid, 'ali', 'zeynep', 'topic', False)    # yönetici konu açma yetkisini alır
assert not s.can(g, 'zeynep', 'topic')
assert raises(s.topic_create, gid, 'zeynep', 'Baslik', 'x')
assert raises(s.set_member_perm, gid, 'veli', 'zeynep', 'topic', True)      # moderatör sadece susturur
s.set_member_perm(gid, 'veli', 'zeynep', 'chat', False)    # moderatör susturur
assert raises(s.chat_send, gid, 'zeynep', 'merhaba')
s.set_member_perm(gid, 'veli', 'zeynep', 'chat', True)
s.chat_send(gid, 'zeynep', 'merhaba')
assert raises(s.set_member_perm, gid, 'ali', 'veli', 'chat', False)         # staff'a perm verilmez
s.set_default_perm(gid, 'ali', 'image', False)
assert not s.can(g, 'zeynep', 'image') and s.can(g, 'veli', 'image')        # staff etkilenmez
assert raises(s.chat_send, gid, 'zeynep', 'resim', str(img))
s.set_member_perm(gid, 'ali', 'zeynep', 'image', True)                      # kişiye özel istisna
m = s.chat_send(gid, 'zeynep', 'resim', str(img))
assert m['image'] and os.path.exists(s.image_path(g, m['image']))
s.reset_member_perms(gid, 'ali', 'zeynep')
assert not s.can(g, 'zeynep', 'image') and s.can(g, 'zeynep', 'topic')   # kişiye özel ayar silindi -> varsayılan

# --- sohbet
s.set_default_perm(gid, 'ali', 'image', True)
s.set_member_perm(gid, 'ali', 'zeynep', 'topic', True)
ids = [x['id'] for x in s.chat_messages(gid)]
assert ids == sorted(ids) and len(ids) == 2
assert len(s.chat_messages(gid, since=ids[0])) == 1
assert raises(s.chat_delete, gid, 'ali' if False else 'zeynep', 99999)
s.chat_delete(gid, 'veli', ids[0])                                           # moderatör siler
assert len(s.chat_messages(gid)) == 1
assert raises(s.chat_send, gid, 'yabanci', 'selam')                          # üye değil

# --- konular
t = s.topic_create(gid, 'zeynep', 'Turnuva', 'Cumartesi turnuva var', str(img))
assert t['image']
s.topic_reply(gid, 'ali', t['id'], 'Katılıyorum')
assert len(s.topic(gid, t['id'])['posts']) == 1
assert any(e[0] == 'zeynep' and e[1] == 'group_info' for e in events)
s.topic_flag(gid, 'veli', t['id'], pinned=True, locked=True)
assert raises(s.topic_flag, gid, 'zeynep', t['id'], pinned=False)
assert raises(s.topic_reply, gid, 'zeynep', t['id'], 'kilitli')
s.topic_reply(gid, 'veli', t['id'], 'moderatör kilitliyken yazabilir')
t2 = s.topic_create(gid, 'ali', 'Yeni', 'x')
assert s.topics(gid)[0]['id'] == t['id']                                     # sabit en üstte
pid = s.topic(gid, t['id'])['posts'][0]['id']
assert raises(s.post_delete, gid, 'zeynep', t['id'], pid)
s.post_delete(gid, 'veli', t['id'], pid)
assert raises(s.topic_delete, gid, 'zeynep', t2['id'])
s.topic_delete(gid, 'ali', t2['id'])

# --- grup resmi
assert raises(s.set_group_avatar, gid, 'zeynep', str(img))
s.set_group_avatar(gid, 'ali', str(img))
p = s.avatar_path(g); assert p and Image.open(p).size == (256, 256)
s.clear_group_avatar(gid, 'ali'); assert s.avatar_path(g) is None

# --- çıkarma / yasak
assert raises(s.kick, gid, 'veli', 'ali')                                    # üstüne dokunamaz
assert raises(s.kick, gid, 'veli', 'zeynep', ban=True)                       # moderatör yasaklayamaz
s.kick(gid, 'veli', 'zeynep')
assert 'zeynep' not in g['members'] and 'zeynep' not in g['perms']
s.join_group(gid, 'zeynep'); s.approve_request(gid, 'ali', 'zeynep')
s.kick(gid, 'ali', 'zeynep', ban=True)
assert raises(s.join_group, gid, 'zeynep')
s.unban(gid, 'ali', 'zeynep'); assert s.join_group(gid, 'zeynep') == 'requested'

# --- onay kapanınca bekleyenler girer
s.update_group(gid, 'sahip', approval=False)
assert 'zeynep' in g['members'] and not g['requests']

# --- ayrılma / devir / silme
assert raises(s.leave_group, gid, 'sahip')                                    # kurucu ayrılamaz
s.transfer_owner(gid, 'sahip', 'ali')
assert s.role_of(g, 'ali') == 'owner' and s.role_of(g, 'sahip') == 'admin'
s.leave_group(gid, 'sahip'); assert 'sahip' not in g['members']
assert raises(s.delete_group, gid, 'veli')
# kalıcılık
s2 = SocialStore(); g2 = s2.group(gid)
assert g2['owner'] == 'ali' and len(g2['topics']) == 1
s.delete_group(gid, 'ali'); assert s.group(gid) is None
assert not (Path(os.environ['SIZOUSE_HOME']) / 'group_files' / gid).exists()

# --- eski veri göçü (görünen ad listeleri -> anahtar)
s.data['groups'].append({'id': '123', 'name': 'Eski', 'owner': 'Sizouse', 'members': ['Sizouse', 'Ali', 'ali']})
s.migrate_groups(lambda r: {'sizouse': 'admin'}.get(r.lower(), r.lower()))
old = s.group('123')
assert old['owner'] == 'admin' and old['members'] == ['admin', 'ali'] and old['approval'] is False
assert s.can(old, 'ali', 'chat')
print('TÜM GRUP TESTLERİ GEÇTİ')
