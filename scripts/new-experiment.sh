#!/usr/bin/env bash
# Bootstrap a new experiment: copy a config template, register the experiment in MLflow.
set -euo pipefail

NAME=${1:?experiment name required}
TEMPLATE=${2:-workloads/qlora-finetune/config/llama32-3b.yaml}

OUT="workloads/qlora-finetune/config/${NAME}.yaml"
if [ -e "$OUT" ]; then
    echo "exists: $OUT"; exit 1
fi

cp "$TEMPLATE" "$OUT"
sed -i.bak "s/experiment: .*/experiment: $NAME/" "$OUT"
rm -f "$OUT.bak"

python -c "
import mlflow, os
mlflow.set_tracking_uri(os.environ['MLFLOW_TRACKING_URI'])
mlflow.set_experiment('$NAME')
print('mlflow experiment created/registered:', '$NAME')
"

echo "edit $OUT then: make -C workloads/qlora-finetune train CONFIG=$OUT RUN_NAME=$NAME"
