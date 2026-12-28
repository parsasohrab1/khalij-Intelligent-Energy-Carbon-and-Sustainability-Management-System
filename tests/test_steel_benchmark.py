import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from app.ml.steel_benchmark import load_series, features, make_frame, split_frame, finite_quantile, replay_forecast
ROOT=Path(__file__).resolve().parents[1]
class SteelTests(unittest.TestCase):
    def test_exact_dataset(self):
        s=load_series(ROOT/"data/raw/steel.zip")
        self.assertEqual(len(s),35040)
    def test_features_are_causal(self):
        idx=pd.date_range("2018-01-01",periods=800,freq="15min")
        s=pd.Series(np.arange(len(idx),dtype=float),index=idx)
        changed=s.copy();changed.iloc[750:]+=1e6
        pd.testing.assert_frame_equal(features(s).iloc[:750],features(changed).iloc[:750])
        frame,_=make_frame(s)
        self.assertEqual(frame.loc[idx[700],"target"],sum(range(701,705)))
    def test_boundaries(self):
        s=load_series(ROOT/"data/raw/steel.zip");frame,_=make_frame(s)
        parts=split_frame(frame)
        for previous,nxt in zip(parts,parts[1:]):
            self.assertLess(previous.index[-1]+pd.Timedelta(hours=1),nxt.index[0])
    def test_quantile(self): self.assertEqual(finite_quantile([1,2,3],.1),3)
    def test_replay_artifact(self):
        import joblib
        a=joblib.load(ROOT/"data/models/steel_benchmark/steel_forecast.joblib")
        s=load_series(ROOT/"data/raw/steel.zip")
        res=replay_forecast(s.iloc[:1000],a,carbon_factor_kg_per_kwh=.4)
        self.assertGreaterEqual(res["prediction_kwh"],0)
        self.assertAlmostEqual(res["scenario_scope2_kgco2e"],res["prediction_kwh"]*.4)
        with self.assertRaises(ValueError): replay_forecast(s.iloc[:50],a)
        with self.assertRaises(ValueError): replay_forecast(s.iloc[:1000],a,carbon_factor_kg_per_kwh=-1)
if __name__=="__main__": unittest.main()
