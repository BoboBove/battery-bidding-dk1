"""
Step 2: Tune LightGBM hyperparameters with Optuna (thesis: "Hyperparameter tuning").

Each Optuna trial trains a model on train with one set of hyperparameters,
stops early when validation MAE stops improving, and reports validation MAE.
Optuna's default TPE sampler then proposes the next set based on earlier trials.

Early stopping here is how the number of trees is tuned together with the
other hyperparameters: it is chosen on the validation sample (Hastie et al.
2009, Sec. 10.12). The best trial's number of trees is saved and then kept
fixed in the daily refits of step 3, which use no early stopping. Tuning is
done once, not every day.

Input:  ml/output/features.parquet
Output: ml/output/params_tuned.json

Docs:
  Optuna quickstart:    https://optuna.readthedocs.io/en/stable/tutorial/10_key_features/001_first.html
  LightGBM parameters:  https://lightgbm.readthedocs.io/en/latest/Parameters.html
  LightGBM tuning tips: https://lightgbm.readthedocs.io/en/latest/Parameters-Tuning.html
"""

import json

import lightgbm as lgb
import optuna
import pandas as pd

from config import FEATURES, FEATURES_PATH, PARAMS_PATH, SEED, TARGET

N_TRIALS = 50               # enough for TPE to settle on a good region
MAX_ROUNDS = 3000           # upper bound; early stopping picks the real number
EARLY_STOPPING_ROUNDS = 100 # stop if val MAE has not improved for 100 trees

df = pd.read_parquet(FEATURES_PATH)
train = df[df["split"] == "train"]
val = df[df["split"] == "val"]


def objective(trial: optuna.Trial) -> float:
    params = {
        # Fixed choices from the thesis
        "objective": "l1",   # MAE loss: robust to the 2022 price spikes
        "verbosity": -1,
        "seed": SEED,
        # Learning rate: smaller = more trees needed, usually more accurate
        "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
        # Tree complexity: the three knobs that limit leaf-wise overfitting
        "num_leaves": trial.suggest_int("num_leaves", 15, 255),
        "max_depth": trial.suggest_int("max_depth", 3, 12),
        "min_data_in_leaf": trial.suggest_int("min_data_in_leaf", 20, 500),
        # Feature and row sampling: each tree sees a random subset (less overfitting)
        "feature_fraction": trial.suggest_float("feature_fraction", 0.5, 1.0),
        "bagging_fraction": trial.suggest_float("bagging_fraction", 0.5, 1.0),
        "bagging_freq": 1,   # redraw the row sample every iteration
        # Regularization weights on leaf values
        "lambda_l1": trial.suggest_float("lambda_l1", 1e-8, 10.0, log=True),
        "lambda_l2": trial.suggest_float("lambda_l2", 1e-8, 10.0, log=True),
    }

    # Datasets are rebuilt every trial because LightGBM fixes some settings
    # (e.g. min_data_in_leaf) when a Dataset is first constructed.
    train_set = lgb.Dataset(train[FEATURES], train[TARGET])
    val_set = lgb.Dataset(val[FEATURES], val[TARGET], reference=train_set)

    model = lgb.train(
        params, train_set,
        num_boost_round=MAX_ROUNDS,
        valid_sets=[val_set],
        callbacks=[lgb.early_stopping(EARLY_STOPPING_ROUNDS, verbose=False)],
    )
    # Remember how many trees were best, so later steps can reuse it
    trial.set_user_attr("best_iteration", model.best_iteration)
    return model.best_score["valid_0"]["l1"]   # validation MAE


optuna.logging.set_verbosity(optuna.logging.WARNING)
study = optuna.create_study(direction="minimize",
                            sampler=optuna.samplers.TPESampler(seed=SEED))
study.optimize(objective, n_trials=N_TRIALS, show_progress_bar=True)

best = study.best_trial
result = {
    "params": {"objective": "l1", "verbosity": -1, "seed": SEED, "bagging_freq": 1,
               **best.params},
    "best_iteration": best.user_attrs["best_iteration"],
    "val_mae": best.value,
}
PARAMS_PATH.write_text(json.dumps(result, indent=2))

print(f"Best validation MAE: {best.value:.1f} DKK/MWh "
      f"with {result['best_iteration']} trees")
print(json.dumps(best.params, indent=2))
print(f"Saved {PARAMS_PATH}")
