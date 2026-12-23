import unittest,sgt
from unittest.mock import patch
from vision import zone_shape,learn_zone,zone_source
from steady import zone
from overlay import geometry
import numpy as np
from settings import defaults

class Zones(unittest.TestCase):
    def test_switch(self):
        self.assertNotIn('clubData',sgt.parse([(50020,'ON','')]))
        for mode in (True,False):
            self.assertIs(sgt.parse([(-1,'Club switch',str(int(mode)))])['clubData'],mode)
    def test_zones(self):
        c=defaults()
        c.update(target=[[0,0],[10,0]],leftLayout='Mirror',aimSet=True)
        for i,(hand,angle,mode) in enumerate([('Righty',90,True),('Lefty',-90,False),('Lefty',-90,True),('Righty',90,False)]):
            c.update(pose=[20,20,angle],clubData=mode)
            if i==1:self.assertIn('fallback',zone_source(c)[2])
            if i>=2:self.assertEqual(zone_source(c)[2],'mirrored')
            with patch('vision.floor',return_value=np.array([[1,1],[5,1],[5,6],[1,6]])+i):
                learn_zone(c,[],c['pose'],hand+(':on' if mode else ':off'))
            self.assertEqual(len(c['hittingZones']),i+1)
        for angle,mode,i in [(90,True,0),(-90,False,1),(-90,True,2),(90,False,3)]:
            c.update(pose=[20,20,angle],clubData=mode)
            np.testing.assert_allclose(zone(c).mean(0),[3+i,3.5+i])
            np.testing.assert_allclose(dict(geometry(c))['Zone'][:4],zone(c))
