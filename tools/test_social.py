import os, tempfile, sys
from pathlib import Path
os.environ['SIZOUSE_HOME']=tempfile.mkdtemp(prefix='szsocial_')
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from sizouse.social import SocialStore
s=SocialStore()
s.request_friend('ali','veli')
assert 'ali' in s.pending_requests('veli')
s.accept_friend('veli','ali')
assert 'veli' in s.friends('ali') and 'ali' in s.friends('veli')
s.send('ali','veli','selam')
assert s.messages('veli','ali')[0]['text']=='selam'
s.remove_friend('ali','veli')
assert 'veli' not in s.friends('ali') and 'ali' not in s.friends('veli')
s.request_friend('ali','veli')
s.ignore_friend('veli','ali')
assert 'ali' not in s.pending_requests('veli')
s.request_friend('ali','veli')
s.accept_friend('veli','ali')
s.block_user('ali','veli')
assert s.is_blocked('ali','veli')
assert 'veli' not in s.friends('ali')
try:
    s.send('ali','veli','test')
    raise AssertionError('blocked messaging should fail')
except ValueError:
    pass
s.unblock_user('ali','veli')
assert not s.is_blocked('ali','veli')
s.comment('ali','veli','Güzel profil')
assert s.comments('veli')[0]['author']=='ali'
ticket=s.ticket('ali','Öneri','Yeni oyun ekleyin','Yeni oyun','Yüksek')
assert ticket['kind']=='Öneri' and ticket['subject']=='Yeni oyun' and ticket['priority']=='Yüksek'
s.update_ticket(ticket['id'], 'Yanıtlandı', 'Öneri alındı.')
assert ticket['status']=='Yanıtlandı' and ticket['reply']=='Öneri alındı.'
s2=SocialStore()
assert len(s2.data['tickets'])==1
print('TÜM SOSYAL SİSTEM TESTLERİ GEÇTİ')
