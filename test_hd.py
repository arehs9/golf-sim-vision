from capture import hd_enabled,hd_grid,HD_TO_GRID
from vision import *
import unittest
class HDTests(unittest.TestCase):
    def test_rigid_fit(self):
        ref=np.asarray([[-1.3,-2.4],[-1.3,2.2],[1.3,-2.2],[1.3,2.4]])
        for a in [90,-90,179.9,-179.9]:
            q=ref@rotation(a)+[30,17]
            learned=dot_reference([(q,a)]*5)
            np.testing.assert_allclose(learned,ref,atol=1e-6)
            self.assertAlmostEqual(dot_fit(learned,q)[0],a)
            with self.assertRaises(ValueError):dot_reference([(q,a)]*4+[(q+1,a)])
    def test_stationary_only(self):
        from unittest.mock import patch
        c=dict(_nativeDots=(None,None),_previousDots=[1,2,3,4],_usedDots=False)
        q=rect(4,5)
        with patch('vision.sticker_points',side_effect=[(q,90),(q,90.1),(q,90.05),(q+1,90)]):
            self.assertAlmostEqual(measured_heading(c,None,None),90.05)
            self.assertEqual(c['_precision'][0],3)
        with patch('vision.sticker_points',side_effect=[(q,90),(q,92)]):
            self.assertAlmostEqual(measured_heading(c,None,None),90)
            self.assertEqual(c['_precision'][0],1)
    def test_grid(self):
        c=dict(elementHD=True,source='HD USB Camera',mode='1280x720 fps=60',flip='None')
        self.assertTrue(hd_enabled(c))
        for update in [dict(rotate=90),dict(lens=[1]),dict(elementHD=False),dict(source='Demo'),dict(mode='1920x1080 fps=30')]:
            self.assertFalse(hd_enabled(dict(c,**update)))
        self.assertEqual(hd_grid(np.zeros((1080,1920,3),np.uint8)).shape,(720,1280,3))
    def test_local_fallback(self):
        from unittest.mock import patch
        c=dict(_nearby=True,useSideDot=True,markerMode='Auto',footX=10,footY=10,
               height=4,ceiling=120,pose=[30,18,90],aimSet=True,target=[[0,0],[10,0]],
               H=np.eye(3),confidence=.85)
        with patch('vision.element_match',return_value=(None,0)),patch('vision.detect',return_value=([10,5,-90],.94)) as full:
            self.assertEqual(track_element(c,None)[0][2],-90)
            full.assert_called_once()
        with patch('vision.element_match',return_value=(object(),.95)),patch('vision.pose',return_value=c['pose']),patch('vision.measured_heading',return_value=90),patch('vision.detect',return_value=(None,0)) as full:
            self.assertIsNone(track_element(c,None)[0])
            full.assert_called_once()
    def test_cord_rotation_guard(self):
        c=dict(useSideDot=True,markerMode='Auto',pose=[23,-7,-91],shift=.7)
        self.assertTrue(weak_rotation(c,[23.15,-7,-86],.87,False))
        self.assertFalse(weak_rotation(c,[23.15,-7,-86],.87,True))
        self.assertFalse(weak_rotation(c,[23.15,28,90],.87,False))
        self.assertFalse(weak_rotation(dict(c,markerMode='No stickers'),[23,-7,-86],.87,False))
    def test_offset_five(self):
        ref=np.array([[-1.3,-2.4],[-1.3,2.2],[1.3,-2.2],[1.3,2.4]])
        cfg=dict(dotReference=ref.tolist(),target=[[0,0],[1,0]])
        for heading in [-88.2,91.8]:
            p=ref@rotation(heading)+[12,-7]
            base=[13.3,-7.1,heading-10]
            dots=[(v,120) for v in p]+[(p[:2].mean(0),118),([16.,-5.],35)]
            found=locate_five(cfg,dots,base)
            self.assertEqual(found[2],1)
            self.assertAlmostEqual(found[1],heading)
            self.assertIsNone(locate_five(cfg,dots[:4],base))
            self.assertIsNone(locate_five(cfg,dots+[(p[2:].mean(0),120)],base))
    def test_side_dot(self):
        from unittest.mock import patch
        for angle in [90,-90]:
            p=[30,18,angle]
            cfg=dict(H=np.diag([.05,.05,1]),width=4,length=7,height=0,ceiling=120,footX=30,footY=18,
                     markerMode='Auto',refs=[dict(element=True)],useSideDot=True,_usedDots=False)
            for sign in [1,-1,0]:
                f=np.zeros((720,1280,3),np.uint8)
                pts=(rect(2.6,5)-[1.3,2.5])@rotation(angle)+p[:2]
                if sign:pts=np.vstack([pts,[-1.3*sign,0]@rotation(angle)+p[:2]])
                for pt in pts:cv.circle(f,tuple(np.rint(pt*20).astype(int)),7,(180,180,180),-1)
                with patch('vision.find_element',return_value=(pts,.91)),patch('vision.pose',return_value=p.copy()):
                    result,_=detect(cfg,f)
                    self.assertEqual(cfg['_sideDot'],sign)
                    self.assertEqual(result is None,sign==-1)
                    if result:self.assertAlmostEqual(result[2],angle)
    def test_native_stickers(self):
        H=np.diag([.05,.05,1])
        for heading in (-90,90):
            raw=np.zeros((1080,1920,3),np.uint8)
            pose=[30,18,heading+1.5]
            c=dict(H=H,width=4,length=7,height=0,ceiling=120,footX=30,footY=18,_nativeDots=(raw,H@HD_TO_GRID))
            corners=(rect(2.6,5)-[1.3,2.5])@rotation(heading)+pose[:2]
            for pt in transform(np.linalg.inv(H@HD_TO_GRID),corners):
                self.assertIsNone(sticker_angle(c,None,pose))
                cv.circle(raw,tuple(np.rint(pt).astype(int)),9,(175,180,172),-1)
            self.assertAlmostEqual(sticker_angle(c,None,pose),heading,places=3)
