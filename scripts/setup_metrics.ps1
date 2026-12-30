param([string]$Kubeconfig = '.tools/kubeconfig', [string]$Python = 'python')
$ErrorActionPreference = 'Stop'
Invoke-WebRequest 'https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.9.2/components.yaml' -OutFile .tools/metrics-server.yaml
docker cp shipping-lab9-control-plane:/var/lib/kubelet/pki/kubelet.crt .tools/kubelet.crt
kubectl --kubeconfig $Kubeconfig -n kube-system create configmap kubelet-serving-ca --from-file=ca.crt=.tools/kubelet.crt --dry-run=client -o yaml | kubectl --kubeconfig $Kubeconfig apply -f -
kubectl --kubeconfig $Kubeconfig -n kube-system create secret tls metrics-serving-tls --cert=secrets/metrics/metrics-server.kube-system.svc/tls.crt --key=secrets/metrics/metrics-server.kube-system.svc/tls.key --dry-run=client -o yaml | kubectl --kubeconfig $Kubeconfig apply -f -
& $Python scripts/secure_metrics_manifest.py
if ($LASTEXITCODE -ne 0) { throw 'Secure Metrics Server manifest generation failed' }
kubectl --kubeconfig $Kubeconfig apply -f .tools/metrics-secure.yaml
$node = (kubectl --kubeconfig $Kubeconfig get nodes -o json | ConvertFrom-Json).items[0]
$nodeAddress = ($node.status.addresses | Where-Object {$_.type -eq 'InternalIP'}).address
$patch = @{
    spec = @{
        template = @{
            spec = @{
                hostAliases = @(@{ip=$nodeAddress;hostnames=@($node.metadata.name)})
                containers = @(@{
                    name = 'metrics-server'
                    args = @('--secure-port=10250', '--kubelet-preferred-address-types=Hostname', '--kubelet-use-node-status-port', '--metric-resolution=15s', '--kubelet-certificate-authority=/kubelet-ca/ca.crt', '--tls-cert-file=/serving/tls.crt', '--tls-private-key-file=/serving/tls.key')
                    volumeMounts = @(@{name='kubelet-ca';mountPath='/kubelet-ca';readOnly=$true}, @{name='serving';mountPath='/serving';readOnly=$true})
                })
                volumes = @(@{name='kubelet-ca';configMap=@{name='kubelet-serving-ca'}}, @{name='serving';secret=@{secretName='metrics-serving-tls'}})
            }
        }
    }
}
$patch | ConvertTo-Json -Depth 12 | Set-Content .tools/metrics-patch.json
kubectl --kubeconfig $Kubeconfig -n kube-system patch deployment metrics-server --type=strategic --patch-file .tools/metrics-patch.json
$caBundle = [Convert]::ToBase64String([IO.File]::ReadAllBytes((Resolve-Path 'secrets/metrics/metrics-server.kube-system.svc/ca.crt')))
@{spec=@{insecureSkipTLSVerify=$false;caBundle=$caBundle}} | ConvertTo-Json | Set-Content .tools/metrics-api-patch.json
kubectl --kubeconfig $Kubeconfig patch apiservice v1beta1.metrics.k8s.io --type=merge --patch-file .tools/metrics-api-patch.json
kubectl --kubeconfig $Kubeconfig -n kube-system rollout status deployment/metrics-server --timeout=120s
