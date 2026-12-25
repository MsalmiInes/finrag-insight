# Option Kubernetes (excellence)

Manifests : `finrag.yaml` (Namespace, ConfigMap, Secret, PostgreSQL et Qdrant en StatefulSet avec volumes persistants,
backend en Deployment + HPA 2→8 pods à 70 % CPU, frontend, Ingress NGINX avec buffering désactivé pour le SSE).

> Ces manifests sont validés au format YAML mais n'ont **pas** été exécutés sur un cluster dans l'environnement de rédaction.
> À tester avec kind ou minikube avant la soutenance.

## Déploiement local (kind)

```bash
# 1. Images (le frontend est construit avec l'URL de l'Ingress)
docker build -f Dockerfile.backend -t finrag-backend:latest .
docker build -f Dockerfile.frontend -t finrag-frontend:k8s --build-arg NEXT_PUBLIC_API_URL=http://finrag.local .

# 2. Cluster avec Ingress
cat <<'EOF' | kind create cluster --name finrag --config=-
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
    kubeadmConfigPatches:
      - |
        kind: InitConfiguration
        nodeRegistration:
          kubeletExtraArgs:
            node-labels: "ingress-ready=true"
    extraPortMappings:
      - {containerPort: 80, hostPort: 80}
EOF
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/main/deploy/static/provider/kind/deploy.yaml
kind load docker-image finrag-backend:latest finrag-frontend:k8s --name finrag

# 3. Metrics server (nécessaire au HPA)
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl -n kube-system patch deploy metrics-server --type=json \
  -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'

# 4. Application (le Secret du fichier est un squelette : on le remplace par le vrai)
kubectl apply -f k8s/finrag.yaml
kubectl -n finrag create secret generic finrag-secrets \
  --from-literal=POSTGRES_USER=finrag --from-literal=POSTGRES_PASSWORD='mot-de-passe-long' \
  --from-literal=LLM_BASE_URL=https://api.groq.com/openai/v1 \
  --from-literal=LLM_API_KEY='TA_CLE' --from-literal=LLM_MODEL=openai/gpt-oss-20b \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n finrag rollout restart deploy/rag-backend

# 5. Nom d'hôte local
echo "127.0.0.1 finrag.local" | sudo tee -a /etc/hosts

# 6. Démo
kubectl -n finrag get pods,svc,ingress,hpa
```

Application sur http://finrag.local. Un `kubectl apply` de `finrag.yaml` réécrit le Secret avec ses valeurs factices :
refaire l'étape 4 après chaque `apply`, ou retirer le Secret du fichier une fois créé.

La collection Qdrant est vide dans un cluster neuf : la restaurer (voir `docs/DEPLOIEMENT.md`) avant de poser une question.
