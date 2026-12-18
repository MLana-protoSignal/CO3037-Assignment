"""Train in memory; one pipeline for training and inference. No external pickle loading."""
import hashlib
import threading
from pathlib import Path

CAT = ['crop ID', 'soil_type', 'Seedling Stage']
NUM = ['MOI', 'temp', 'humidity']
FEATURES = CAT + NUM
PARAMS = dict(boosting_type='gbdt', num_leaves=10, max_depth=8, learning_rate=.03,
              n_estimators=300, min_child_samples=30, subsample=.9, subsample_freq=1,
              colsample_bytree=.8, reg_alpha=.1, reg_lambda=1., importance_type='gain',
              force_col_wise=True, verbosity=-1, random_state=42)

class Engine:
    def __init__(self, cfg, callback=lambda _: None):
        self.cfg, self.callback = cfg, callback
        self.lock = threading.RLock()
        self.model = None
        self.info = {'ai_status': 'NOT_READY'}
        self.categories, self.ranges, self.profiles = {}, {}, set()

    def status(self):
        with self.lock: return dict(self.info)

    def start(self):
        with self.lock:
            if self.info['ai_status'] == 'TRAINING': return False
            self.model = None
            self.info = {'ai_status': 'TRAINING'}
        threading.Thread(target=self._run, daemon=True, name='ai-train').start()
        return True

    def _run(self):
        try:
            self.callback(self.status())
            self.fit()
        except Exception as e:
            with self.lock:
                self.model = None
                self.info = {'ai_status': 'FAILED', 'ai_error': str(e)[:250]}
        self.callback(self.status())

    def fit(self):
        import io, time
        import pandas as pd
        from sklearn.compose import ColumnTransformer
        from sklearn.preprocessing import OneHotEncoder
        from sklearn.pipeline import Pipeline
        from sklearn.model_selection import StratifiedKFold, cross_validate
        from sklearn.metrics import precision_score, recall_score, f1_score
        from lightgbm import LGBMClassifier
        raw = Path(self.cfg['dataset_path']).read_bytes()
        df = pd.read_csv(io.BytesIO(raw))
        if not set(FEATURES + ['result']).issubset(df.columns): raise ValueError('CSV missing required columns')
        total = len(df)
        df = df[df.result.isin([0, 1])][FEATURES + ['result']].copy()
        binary = len(df)
        for c in CAT: df[c] = df[c].astype('string').str.strip()
        for c in NUM: df[c] = pd.to_numeric(df[c], errors='coerce')
        df = df.dropna()
        df = df[(df.MOI.between(0,100)) & (df.humidity.between(0,100)) & (df.temp.between(-40,85))]
        for c in CAT: df = df[df[c] != '']
        # Avoid duplicate samples crossing validation folds; reject contradictory labels.
        if (df.groupby(FEATURES).result.nunique() > 1).any(): raise ValueError('conflicting labels for identical inputs')
        df = df.drop_duplicates()
        y = (df.result == self.cfg['irrigation_label']).astype(int)
        folds = self.cfg['cv_folds']
        if len(y.value_counts()) != 2 or y.value_counts().min() < folds: raise ValueError('not enough samples per class')
        X = df[FEATURES]
        pre = ColumnTransformer([('cat', OneHotEncoder(handle_unknown='error', sparse_output=False), CAT), ('num','passthrough',NUM)]).set_output(transform='pandas')
        model = Pipeline([('pre',pre), ('model',LGBMClassifier(**PARAMS,n_jobs=self.cfg['n_jobs']))])
        # Evaluate the configured operational probability threshold, not just default .5.
        from sklearn.metrics import accuracy_score
        def score(metric):
            def f(est, x, y):
                pred = (est.predict_proba(x)[:,1] > self.cfg['probability_threshold']).astype(int)
                return metric(y,pred)
            return f
        # Evaluation folds may contain unseen categories in small datasets: fail closed.
        scoring = {'accuracy':score(accuracy_score), 'precision':score(lambda y,p:precision_score(y,p,zero_division=0)), 'recall':score(lambda y,p:recall_score(y,p,zero_division=0)), 'f1':score(lambda y,p:f1_score(y,p,zero_division=0))}
        cv = cross_validate(model,X,y,cv=StratifiedKFold(folds,shuffle=True,random_state=42),scoring=scoring,error_score='raise',n_jobs=1)
        metrics = {f'ai_{k}':float(cv['test_'+k].mean()) for k in scoring}
        info = dict(ai_status='READY', ai_model='LightGBM', ai_samples=len(df), ai_binary_samples=binary, ai_total_samples=total, ai_dataset_sha256=hashlib.sha256(raw).hexdigest(), ai_trained_at=int(time.time()*1000), **metrics)
        if metrics['ai_f1'] < self.cfg['min_f1'] or metrics['ai_recall'] < self.cfg['min_recall']: raise ValueError(f'validation below gate: {metrics}')
        model.fit(X,y)
        with self.lock:
            self.categories = {c:sorted(df[c].unique().tolist()) for c in CAT}
            self.ranges = {c:(float(df[c].min()),float(df[c].max())) for c in NUM}
            self.profiles = set(map(tuple,df[CAT].itertuples(index=False,name=None)))
            self.model, self.info = model, info
        return info

    def validate_profile(self, profile):
        with self.lock:
            vals = tuple(profile[k] for k in CAT)
            return self.model is not None and vals in self.profiles

    def supported_profiles(self):
        with self.lock:
            return sorted(self.profiles) if self.model is not None else []

    def predict(self, profile, data):
        import pandas as pd
        with self.lock:
            if self.model is None: raise ValueError('AI not ready')
            if not self.validate_profile(profile): raise ValueError('unknown crop/soil/stage combination')
            row = {**{k:profile[k] for k in CAT}, 'MOI':data['soil_moisture'], 'temp':data['temperature'], 'humidity':data['air_humidity']}
            outside = []
            for name in NUM:
                low, high = self.ranges[name]
                if not low <= row[name] <= high:
                    outside.append(f'{name}={row[name]:g} [{low:g}, {high:g}]')
            if outside:
                raise ValueError('sensor outside training range: ' + ', '.join(outside))
            p = float(self.model.predict_proba(pd.DataFrame([row],columns=FEATURES))[0,1])
            return p, p > self.cfg['probability_threshold']
