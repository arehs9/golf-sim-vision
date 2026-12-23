from main import *
import unittest,tempfile,urllib.request as net
class Tests(unittest.TestCase):
    def test_true_mirror(self):
        from steady import zone
        c=self.c;c.update(leftLayout='Mirror',target=[[0,0],[10,0]],zoneX=-20,zoneY=3,
                           pose=[24,28,90],zoneCorners=[[-4,4],[-4,-3],[4,-3],[4,2]])
        right=zone(c)
        c['pose']=[24,-4,-90]
        expected=right*[1,-1]+[0,24]
        np.testing.assert_allclose(zone(c),expected,atol=.0001)
        np.testing.assert_allclose(dict(geometry(c))['Zone'][:4],expected,atol=.0001)
        c['pose']=[24,28,90]
        np.testing.assert_allclose(zone(c),right)
    def test_color_balls(self):
        from steady import white_ball,learn_ball
        c=self.c;c.update(zoneCorners=[[-7,-7],[7,-7],[7,7],[-7,7]],ballMode='Automatic')
        for color in [(0,230,240),(25,90,240),(130,60,235),(200,50,10)]:
            f=np.zeros((720,1280,3),np.uint8)
            cv.circle(f,(720,360),17,color,-1)
            self.assertIsNone(white_ball(dict(c,ballMode='White only'),f))
            np.testing.assert_allclose(white_ball(c,f),[36,18],atol=.1)
            sig=learn_ball(c,f,[720,360])
            learned=dict(c,ballMode='Learned',ballSignature=sig)
            self.assertIsNotNone(white_ball(learned,f))
            cv.line(f,(709,360),(731,360),(210,210,210),8)
            self.assertIsNotNone(white_ball(c,f))
            cv.circle(f,(640,360),17,color,-1)
            self.assertIsNone(white_ball(c,f))
        f.fill(0)
        cv.circle(f,(720,360),17,(0,255,255),2)
        self.assertIsNone(white_ball(c,f))
        with self.assertRaises(ValueError):learn_ball(c,f,[720,360])
        cv.line(f,(660,360),(770,360),(50,220,255),2)
        self.assertIsNone(white_ball(c,f))
    def test_false_side_match(self):
        from unittest.mock import patch
        c=dict(self.c,aimSet=True,target=[[0,0],[10,0]],refs=[dict(element=True)])
        with patch('vision.find_element',return_value=(object(),.906)),patch('vision.sticker_angle',return_value=None):
            for mode in ['Auto','No stickers']:
                c['markerMode']=mode
                for ang,valid in [(-119.02,False),(-90,True),(88.75,True)]:
                    with patch('vision.pose',return_value=[-8.55,-9.87,ang]):
                        self.assertEqual(detect(c,None)[0] is not None,valid)
    def test_four_stickers(self):
        c=self.c;c.update(width=4,length=7)
        for heading in (90,-90):
            f=np.zeros((720,1280,3),np.uint8)
            p=[30,18,heading+2]
            for i,point in enumerate((rect(2.5,5)-[1.25,2.5])@rotation(heading)+p[:2]):
                self.assertIsNone(sticker_angle(c,f,p))
                cv.circle(f,tuple(np.rint(point*20).astype(int)),7,(160,160,160),-1)
            self.assertAlmostEqual(sticker_angle(c,f,p),heading)
    def test_paired_straight(self):
        c=self.c;c.update(pairedStraight=True,aimSet=True,target=[[0,0],[10,0]],matWidth=48,matLength=24)
        for y,a in [(28,90),(28,85),(-4,-90)]:
            c['pose']=[26,y,a]
            guides=[p for k,p in geometry(c) if k=='Straight']
            self.assertEqual(len(guides),4)
            for p,side in zip(guides,[-4,-4,28,28]):
                np.testing.assert_allclose(p[:,1],side)
                self.assertAlmostEqual(np.linalg.norm(p[1]-p[0]),18)
                self.assertGreaterEqual(min(abs(p[:,0]-26)),5)
        c['styles']['Straight']['length']=24.
        for k,p in geometry(c):
            if k=='Straight':self.assertAlmostEqual(np.linalg.norm(p[1]-p[0]),12)
    def test_quick_ball(self):
        c=self.c;c.update(quickBall=True,followBall=True,zoneCorners=[[-7,-7],[7,-7],[7,7],[-7,7]])
        f=np.zeros((720,1280,3),np.uint8)
        s=Steady();s.until=1
        for n,x in enumerate((690,700,710,720,720,720)):
            f.fill(0);cv.circle(f,(x,360),17,(255,255,255),-1)
            self.assertFalse(s.update(c,f,n*.1,n<4))
        self.assertIsNone(s.ring)
        self.assertTrue(s.update(c,f,.6,True))
        self.assertEqual(s.ring,s.ball)
        cv.circle(f,(650,360),17,(255,255,255),-1)
        for n in range(5):self.assertFalse(s.update(c,f,.7+n*.1))
        f.fill(0);cv.circle(f,(650,360),17,(255,255,255),-1)
        self.assertFalse(s.update(c,f,1.2))
        self.assertFalse(s.update(c,f,1.3))
        self.assertTrue(s.update(c,f,1.4))
    def test_monitor_trim(self):
        c=self.c;c.update(target=[[0,0],[10,0]],pose=[20,25,90])
        before=list(geometry(c))
        c['edgeTrim']={'Righty':dict(away=1.5,along=0,degrees=4)}
        after=list(geometry(c))
        for (key,p),(_,q) in zip(before,after):
            if key!='Monitor':np.testing.assert_allclose(p,q)
        first=next(p for k,p in before if k=='Monitor')
        second=next(p for k,p in after if k=='Monitor')
        np.testing.assert_allclose(second[:2].mean(0)-first[:2].mean(0),[0,1.5],atol=1e-6)
        self.assertAlmostEqual(angle(second[1]-second[0]),94)
    def test_sgt_circle(self):
        c=self.c;c.update(followBall=True,zoneCorners=[[-7,-7],[7,-7],[7,7],[-7,7]])
        f=np.zeros((720,1280,3),np.uint8);s=Steady()
        cv.circle(f,(720,360),17,(255,255,255),-1)
        for n in range(6):s.update(c,f,n)
        initial=s.ball
        self.assertIsNotNone(s.ring)
        s.ring=None
        self.assertNotIn('Ball',dict(geometry(dict(c,ring=None,activeBall=initial))))
        for n in range(6):s.update(c,f,10+n)
        self.assertEqual(s.ring,initial)
        self.assertEqual(s.ball,initial)
    def test_straight_guide(self):
        c=self.c;c.update(aimSet=True,target=[[0,0],[10,0]],tolerance=.5)
        for angle in (92,-88):
            c['pose']=[20,15,angle]
            dashes=[p for k,p in geometry(c) if k=='Straight']
            self.assertGreater(len(dashes),5)
            np.testing.assert_allclose(dashes[0][0],dict(geometry(c))['Heading'][0])
            np.testing.assert_allclose(dashes[-1][-1],[56,15])
            c['pose'][2]-=2
            self.assertNotIn('Straight',dict(geometry(c)))
    def test_sgt_detection(self):
        def state(*fields):return sgt.parse([(50020,x,'') for x in fields])['state']
        self.assertEqual(state('Find Ball'),'Find Ball')
        self.assertEqual(state('Ball detected in hitting area. Swing away!','Detecting'),'Detected')
        self.assertEqual(state('No Ball Detected','Detecting'),'Find Ball')
        self.assertEqual(state(),'Unavailable')
        c=self.c;c.update(redZone=True,zoneCorners=[[-4,-4],[4,-4],[4,4],[-4,4]])
        self.assertIn('fill="#ff0000"',svg(c))
        self.assertNotIn('fill="#ff0000"',svg(c,'Verify'))
        c['redZone']=False
        self.assertNotIn('<polygon',svg(c))
        f=np.zeros((720,1280,3),np.uint8);cv.circle(f,(700,360),17,(255,255,255),-1)
        c['followBall']=True;s=Steady()
        for n in range(15):s.update(c,f,n,False)
        self.assertIsNone(s.ball)
    def test_sgt_shots(self):
        s=sgt.Session();c=dict(sgtShots=True,sgtFeedback=True)
        for i,n in enumerate([10,10,11,11,0]):
            s.update(dict(number=n,speed=3.4,hla=-2.4,feet=7.2),c,i)
        self.assertEqual(s.count,1);self.assertIn('7.2 ft',s.feedback)
        s.update({},c,12);self.assertFalse(s.feedback)
    def test_sgt_putt_learning(self):
        cal=sgt.PuttCalibration();c=self.c
        from unittest.mock import patch
        with patch('steady.white_ball',return_value=[np.array([30.,0.])]):
            for n in range(3):
                cal.armed=(0,np.array([0.,0.]),np.array([1.,0.]),[])
                cal.shot(dict(putter=True,feet=5),1)
                for i in range(6):cal.watch(c,None,2+i*.2,None,False)
        self.assertEqual(c['sgtScale'],6)
    def test_side_switch(self):
        self.assertEqual(side_at(535,720),'Righty')
        self.assertEqual(side_at(115,720),'Lefty')
        self.assertIsNone(side_at(365,720))
        c=self.c;c.update(target=[[0,0],[10,0]],ideal=[25,35],zoneX=-18,zoneY=2,putt='Both')
        c['pose']=[25,35,90]
        ball=dict(geometry(c))['Ball']
        c['pose']=[21,-1,-90]
        np.testing.assert_allclose(dict(geometry(c))['Ball'][:-1].mean(0),ball[:-1].mean(0))
        self.assertEqual(advice(c),'ALIGNED')
        for k,path in geometry(c):
            if k in ('Putting','Heading','Target'):self.assertGreater(path[-1,0],path[0,0])
    def test_steady_ball(self):
        c=self.c;c.update(followBall=True,zoneCorners=[[-7,-7],[7,-7],[7,7],[-7,7]])
        f=np.zeros((720,1280,3),np.uint8);s=Steady()
        cv.circle(f,(720,360),17,(255,255,255),-1)
        for n in range(5):self.assertFalse(s.update(c,f,n*.2))
        self.assertTrue(s.update(c,f,1));original=s.ball
        c['activeBall']=original
        paths=dict(geometry(c))
        np.testing.assert_allclose(paths['Putting'][0],original)
        self.assertFalse(s.update(c,np.full_like(f,200),1))
        self.assertAlmostEqual(s.until,1.8)
        cv.circle(f,(640,360),17,(255,255,255),-1)
        for n in range(12):self.assertFalse(s.update(c,f,2+n*.2))
        self.assertEqual(original,s.ball)
        for x in (730,680):
            f.fill(0);cv.circle(f,(x,360),17,(255,255,255),-1)
            for n in range(9):self.assertFalse(s.update(c,f,5+n*.2))
            self.assertEqual(s.update(c,f,6.8),x==680)
        self.assertNotEqual(original,s.ball)
        before=s.ball
        s.monitor_changed(c)
        self.assertEqual(before,s.ball)
    def test_club_guides(self):
        c=self.c;c.update(target=[[0,0],[10,0]],activeBall=[25,15])
        for a in (90,-90):
            c['pose'][2]=a
            lines=dict(geometry(c))
            self.assertTrue(np.all(lines['Stance'][:,1]<0) if a==90 else np.all(lines['Stance'][:,1]>c['matLength']))
            dashes=[p for k,p in geometry(c) if k=='Backstroke']
            self.assertGreater(len(dashes),5)
            self.assertTrue(all(np.all(p[:,0]<25) and np.allclose(p[:,1],15) for p in dashes))
    def test_center_ticks(self):
        c=dict(self.c,matWidth=48,matLength=24,target=[[0,0],[1,0]])
        ticks=[path for k,path in geometry(c) if k=='Target']
        np.testing.assert_allclose(ticks,[[[0,12],[2,12]],[[46,12],[48,12]]],atol=1e-5)
    def test_hole(self):
        c=self.c
        p=dict(geometry(c))['Putting'][0]
        pt=transform(np.linalg.inv(c['H']),[p+[2,-12]])[0]
        c.update(sixDistance=hole_distance(dict(c,ceiling=1e8),pt),sixHole=True)
        self.assertAlmostEqual(c['sixDistance'],12)
        for n in range(3,7):self.assertIn(f'>{n}ft</text>',svg(c))
        self.assertEqual(svg(c).count('10 stimp'),1)
        self.assertEqual(svg(c).count('fill="#ffda62"/>'),1)
        self.assertEqual(putt_distances(c),{3:6,4:8,5:10,6:12})
        c.update(threeDistance=9)
        self.assertEqual(putt_distances(c),{3:9,4:10,5:11,6:12})
        self.assertNotIn('6ft',svg(c,'Verify'))
        c['sixHole']=False
        self.assertNotIn('6ft',svg(c))
    def test_hole_clipping(self):
        c=self.c;c.update(sixHole=True,sixDistance=18.)
        self.assertNotIn('6ft',svg(c))
        for n in [3,4,5]:self.assertIn(f'{n}ft',svg(c))
        c['pose'][1]+=5
        self.assertIn('6ft',svg(c))
    def test_monitor_edges(self):
        c=self.c
        for angle in (0,90,137):
            c['pose']=[20,30,angle]
            edge,line=[p for k,p in geometry(c) if k=='Monitor']
            np.testing.assert_allclose(edge[1],line[0])
            self.assertAlmostEqual(np.linalg.norm(line[1]-line[0]),8)
            self.assertAlmostEqual(np.dot(edge[1]-edge[0],line[1]-line[0]),0)
            self.assertAlmostEqual(np.linalg.norm(edge[2]-edge[1]),2)
    def test_screen_end(self):
        p=rect(62,36)+[770,515]
        for end,expected in [('right',90),('left',-90)]:
            for i in range(4):
                q=element_axis(dict(self.c,screenEnd=end),np.roll(p,i,axis=0))
                self.assertEqual(pose(self.c,q)[2],expected)
                self.assertEqual(np.linalg.norm(q[1]-q[0]),36)
    def test_fixed_outline(self):
        c=self.c;c.update(outline=True,matWidth=48,matLength=24)
        expected=[[0,0],[48,0],[48,24],[0,24],[0,0]]
        for pose in [[0,0,0],[20,17,75]]:
            c['pose']=pose
            np.testing.assert_allclose(dict(geometry(c))['Mat'],expected)
            self.assertIn('#52F6FF',svg(c,camera=True))
            self.assertIn('#52F6FF',svg(c))
    def setUp(self):
        self.c=c=defaults();c['height']=0
        c['H']=mapping(rect(1280,720),rect(64,36));c['P']=mapping(rect(64,36),rect(1920,1080))
    def test_map(self):
        a=[[0,0],[300,20],[270,220],[10,190]]
        np.testing.assert_allclose(transform(mapping(a,rect(10,5)),a),rect(10,5),atol=.001)
    def test_height(self):
        self.c['height']=12
        np.testing.assert_allclose(floor(self.c,[[840,360]],True),[[41,18]])
    def test_rotation(self):
        self.assertEqual(wrap(359),-1);self.assertAlmostEqual(angle([0,-1]@rotation(35)),35)
    def test_shift(self):
        cfg=dict(self.c,shift=.75)
        self.assertEqual(filtered_pose([0,0,0],[.5,0,2],cfg),[0,0,2])
        self.assertEqual(filtered_pose([0,0,0],[.8,0,.1],cfg),[.8,0,0])
        self.assertFalse(moved([0,0,0],[.5,0,0],cfg))
        self.assertFalse(moved([0,0,0],[.2,0,.4],self.c))
        self.assertTrue(moved([0,0,0],[.26,0,0],self.c))
    def test_geometry(self):
        self.assertIn('polyline',svg(self.c))
        np.testing.assert_allclose(dict(geometry(self.c))['Zone'][0],[29,10])
    def test_tracking(self):
        c=self.c;c['refs']=[reference(synthetic(),[[360,240],[480,240],[480,480],[360,480]])]
        p,s=detect(c,synthetic(460,5));print('Synthetic',p,s)
        np.testing.assert_allclose(p,[23,18,5],atol=.2)
        self.assertIsNone(detect(c,np.zeros((720,1280,3),np.uint8))[0])
    def test_ball(self):
        f=np.zeros((720,1280,3),np.uint8)
        cv.circle(f,(410,280),17,(255,255,255),-1)
        np.testing.assert_allclose(ball_pixel(self.c,f),[410,280])
        cv.circle(f,(710,280),17,(255,255,255),-1)
        self.assertIsNone(ball_pixel(self.c,f))
    def test_corners(self):
        c=self.c;pts=[[600,120],[800,140],[820,450],[580,420]]
        expected=floor(dict(c,height=.84),pts,True)
        learn_zone(c,pts,c['pose'])
        np.testing.assert_allclose(dict(geometry(c))['Zone'][:4],expected)
        c['pose']=[30,15,90]
        np.testing.assert_allclose(dict(geometry(c))['Zone'][:4],(expected-[21,18])@rotation(90)+[30,15])
    def test_buffer(self):
        cam=Camera(self.c)
        for i in range(20):cam.push(i,b'abc')
        self.assertEqual(cam.size,27);self.assertEqual(len(segment(cam.buffer,17,self.c)),6)
    def test_config(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'c.json';save(self.c,p);self.assertEqual(load(p),self.c)
    def test_api(self):
        class Fake:
            stats={'status':{'ok':True}}
            class command:
                emit=lambda x:None
        srv=serve(Fake,0);url=f'http://127.0.0.1:{srv.server_port}/api/'
        self.assertTrue(json.load(net.urlopen(url+'status'))['ok'])
        self.assertTrue(json.load(net.urlopen(url+'start',b''))['queued'])
        with self.assertRaises(net.HTTPError):net.urlopen(net.Request(url+'stop',b'',{'Origin':'http://invalid'}))
        srv.shutdown();srv.server_close()
    def test_video(self):
        with tempfile.TemporaryDirectory() as d:
            self.c['folder']=d;b=jpeg(synthetic());p=export([(i/30,b) for i in range(30)],self.c)
            cap=cv.VideoCapture(p);self.assertTrue(cap.read()[0]);self.assertEqual(cap.get(7),30);cap.release()
if __name__=='__main__':unittest.main(verbosity=2)
