#!/bin/bash
# Submit E5 follow-up runs to Kubernetes: bash experiments/e5/k8s_submit.sh n3k n13k ...
# Uses the current kubectl context; NS is the personal namespace (default: the only one ending in -ns).
set -euo pipefail
cd "$(dirname "$0")"
NS="${NS:-$(kubectl get ns -o name | sed -n 's#^namespace/\(.*-ns\)$#\1#p' | head -1)}"
BRANCH="${BRANCH:-claude/project-thread-76hz9m}"
[ -n "$NS" ] || { echo "Set NS to your namespace (Rancher: Projects/Namespaces)"; exit 1; }
kubectl -n "$NS" get pvc e5-work >/dev/null 2>&1 || kubectl -n "$NS" apply -f - <<PVC
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: e5-work}
spec:
  accessModes: [ReadWriteMany]
  storageClassName: nfs-csi
  resources: {requests: {storage: 100Gi}}
PVC
for run in "$@"; do
  sed -e "s#__RUN__#$run#g" -e "s#__BRANCH__#$BRANCH#g" k8s_followup.yaml | kubectl -n "$NS" apply -f -
done
kubectl -n "$NS" get jobs,pods -l app=e5-followup
