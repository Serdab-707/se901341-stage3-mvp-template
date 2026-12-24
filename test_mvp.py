import sys, os, time, unittest, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
import services as s
P = ('أحمد','9990001112',25,'0790000000')
class TestMVP(unittest.TestCase):
    def setUp(self):
        self.c = s.connect(':memory:')
        for e, r in (('a@x.jo','Admin'),('u@x.jo','User'),('v@x.jo','User')): s.register(self.c,'n',e,'079','secret1',r)
        self.a, self.u, self.v = (s.login(self.c,e,'secret1') for e in ('a@x.jo','u@x.jo','v@x.jo'))
        self.t = s.save_tour(self.c,self.a,'T','البتراء','d','2027-01-01',25,10)
    def seats(self): return s.one(self.c,'SELECT available_seats FROM Tours')[0]
    def test_wrong_password(self):
        with self.assertRaises(s.AppError): s.login(self.c,'u@x.jo','bad')
    def test_duplicate_email(self):
        with self.assertRaises(s.AppError): s.register(self.c,'n','u@x.jo','079','secret1')
    def test_role_guard(self):
        with self.assertRaises(PermissionError): s.delete_tour(self.c,self.u,self.t)
    def test_search(self):
        self.assertEqual(len(s.search(self.c,'البتراء','2027-01-01')),1)
    def test_book_and_speed(self):
        start = time.time(); s.book(self.c,self.u,self.t,2,[P,P]); s.search(self.c)
        self.assertEqual(self.seats(),8); self.assertLess(time.time()-start,3)
    def test_overbooking(self):
        with self.assertRaises(s.AppError): s.book(self.c,self.u,self.t,11,[P]*11)
        self.assertEqual(self.seats(),10)
    def test_mismatch(self):
        with self.assertRaises(s.AppError): s.book(self.c,self.u,self.t,2,[P])
    def test_rollback_bad_participant(self):
        with self.assertRaises(s.AppError): s.book(self.c,self.u,self.t,2,[P,('x','1',999,'0')])
        self.assertEqual(self.seats(),10)
        self.assertIsNone(s.one(self.c,'SELECT 1 FROM Bookings'))
    def test_modify_cancel(self):
        b = s.book(self.c,self.u,self.t,1,[P]); s.modify(self.c,self.u,b,[P,P]); self.assertEqual(self.seats(),8)
        s.cancel(self.c,self.u,b); self.assertEqual(self.seats(),10)
    def test_other_user_blocked(self):
        b = s.book(self.c,self.u,self.t,1,[P])
        with self.assertRaises(PermissionError): s.cancel(self.c,self.v,b)
    def test_full_status(self):
        s.book(self.c,self.u,self.t,10,[P]*10)
        self.assertEqual(s.one(self.c,'SELECT status FROM Tours')[0],'Full')
    def test_report_manifest_cancel_tour(self):
        s.book(self.c,self.u,self.t,2,[P,P])
        self.assertEqual(s.report(self.c,self.a)[0]['revenue'],50)
        self.assertEqual(len(s.manifest(self.c,self.a,self.t)),2)
        s.delete_tour(self.c,self.a,self.t); self.assertEqual(self.seats(),10)
    def test_web_pages(self):
        import app
        app.DB = os.path.join(tempfile.mkdtemp(),'w.db'); w = app.app.test_client()
        s.register(s.connect(app.DB),'m','a@x.jo','079','secret1','Admin')
        w.get('/login')
        with w.session_transaction() as x: tok = x['t']
        w.post('/login',data=dict(t=tok,act='in',email='a@x.jo',pw='secret1'))
        w.post('/admin',data=dict(t=tok,act='save',title='T',dest='d',desc='d',date='2027-01-01',price='5',cap='4'))
        for url in ('/','/admin','/my','/book/1','/manifest/1'): self.assertEqual(w.get(url).status_code,200,url)
if __name__ == '__main__': unittest.main()
