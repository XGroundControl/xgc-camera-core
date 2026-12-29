"""Publication facts remain independent from ROS and the camera calibrator."""
import copy
import json
import unittest

from xgc_camera_ros1 import record_facts as FACTS

SOURCE = {'id':'camera:world:optical','instanceId':'epoch','kind':'camera-extrinsic','resolutionId':'frozen-resolution'}
FROZEN = {'status':'resolved','resolvedOpticalPose':{'translation':[1,2,3], 'quaternionXyzw':[0,0,0,1]},
          'targetCoordinates':{'worldOffset':[0,0,0]},'resolutionId':'frozen-resolution'}
TRANSFORMS = [{'parentFrame':'world','childFrame':'optical','translation':[1,2,3],'quaternionXyzw':[0,0,0,1]}]


class PublicationFactsTest(unittest.TestCase):
    def owner(self, emit=None, warn=None):
        self.sent = []
        self.warnings = []
        return FACTS.AppliedTransformFacts(SOURCE, emit or self.sent.append, warn or self.warnings.append,
            lambda ros: {'rosTimeNs':str(ros),'unixTimeNs':'1800000000000000123','monotonicTimeNs':str(ros)})

    def test_immutable_fact_dedup_update_and_exact_clock(self):
        owner = self.owner(); transforms=copy.deepcopy(TRANSFORMS); frozen=copy.deepcopy(FROZEN)
        owner.applied(transforms, frozen, 1800000000000000123)
        owner.applied(transforms, frozen, 1800000000000000124)
        transforms[0]['translation'][0]=9; frozen['resolvedOpticalPose']['translation'][0]=9
        owner.applied(transforms, frozen, 1800000000000000125)
        first,second=map(json.loads,self.sent)
        self.assertEqual(first['values']['transforms'][0]['translation'][0],1)
        self.assertEqual(first['effectiveAt']['rosTimeNs'],'1800000000000000123')
        self.assertEqual(second['sequence'],2)
        self.assertEqual(second['values']['transforms'][0]['translation'][0],9)
        self.assertEqual(first['source'],SOURCE)
        self.assertEqual(first['provenance']['selectionConfirmation'],'owned-by-SelectionStore-not-this-fact')

    def test_failed_transport_retries_same_sequence_timestamp_and_bytes(self):
        attempts=[]; fail=[True]
        def emit(text):
            attempts.append(text)
            if fail[0]: raise OSError('transport')
        owner=self.owner(emit)
        owner.applied(TRANSFORMS,FROZEN,123)
        owner.applied(TRANSFORMS,FROZEN,456)
        fail[0]=False; owner.flush()
        self.assertEqual(len(attempts),3)
        self.assertEqual(len(set(attempts)),1)
        self.assertEqual(json.loads(attempts[-1])['effectiveAt']['rosTimeNs'],'123')

    def test_queue_overflow_preserves_sequence_gap_and_does_not_gate(self):
        def fail(_): raise OSError('transport')
        owner=self.owner(fail); owner.MAX_PENDING=2
        for value in range(5):
            frozen=copy.deepcopy(FROZEN); frozen['candidate']=value
            owner.applied(TRANSFORMS,frozen,value)
        self.assertEqual([json.loads(s)['sequence'] for s in owner.pending],[4,5])
        self.assertTrue(any('overflow' in warning for warning in self.warnings))

    def test_uncalibrated_stop_and_diagnostic_failure(self):
        def fail(_): raise OSError('diagnostic')
        owner=self.owner(warn=fail)
        frozen=copy.deepcopy(FROZEN); frozen['status']='uncalibrated'
        owner.applied(TRANSFORMS,frozen,1); owner.stop(2); owner.stop(3)
        self.assertEqual(len(self.sent),2)
        initial,stop=map(json.loads,self.sent)
        self.assertFalse(initial['values']['calibrated'])
        self.assertEqual(stop['event'],'stopped')
        self.assertEqual(stop['provenance']['boundary'],'producer-shutdown')
        owner=self.owner(emit=fail,warn=fail)
        owner.applied(TRANSFORMS,FROZEN,1); owner.flush(); owner.stop(2)
