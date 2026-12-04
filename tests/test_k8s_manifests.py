from pathlib import Path

import yaml

K8S_DIR = Path(__file__).parents[1] / "k8s" / "base"
APP_SERVICES = {
    "gateway", "ui", "profile", "orchestrator", "scouts", "tools", "kb",
    "analyst", "ideation", "validators", "scorer", "verdict", "critic", "agentops",
}


def load_resources():
    resources = []
    for path in K8S_DIR.glob("*.yaml"):
        if path.name == "kustomization.yaml":
            continue
        resources.extend(item for item in yaml.safe_load_all(path.read_text()) if item)
    return resources


def test_every_application_has_pinned_deployment_and_service():
    resources = load_resources()
    deployments = {item["metadata"]["name"]: item for item in resources if item["kind"] == "Deployment"}
    services = {item["metadata"]["name"] for item in resources if item["kind"] == "Service"}

    assert APP_SERVICES <= deployments.keys()
    assert APP_SERVICES <= services
    for name in APP_SERVICES:
        deployment = deployments[name]
        pod = deployment["spec"]["template"]["spec"]
        container = pod["containers"][0]
        assert deployment["metadata"]["namespace"] == "idea-validator"
        assert container["image"].endswith(":IMAGE_TAG")
        assert pod["securityContext"]["runAsUser"] == 1000
        assert pod["securityContext"]["fsGroup"] == 1000
        assert container["securityContext"]["runAsNonRoot"] is True
        assert container["readinessProbe"]["httpGet"]["path"] == "/ready"
        assert container["livenessProbe"]["httpGet"]["path"] == "/health"


def test_application_images_use_the_kubernetes_volume_owner_id():
    for service in APP_SERVICES:
        dockerfile = Path(__file__).parents[1] / "services" / service / "Dockerfile"
        assert "useradd --uid 1000 --gid 1000 -m app" in dockerfile.read_text()


def test_m11_configmap_matches_the_verdict_engine_source_file():
    resources = load_resources()
    configmap = next(
        item for item in resources
        if item["kind"] == "ConfigMap" and item["metadata"]["name"] == "verdict-config"
    )

    source = yaml.safe_load((Path(__file__).parents[1] / "config" / "verdict.yaml").read_text())
    deployed = yaml.safe_load(configmap["data"]["verdict.yaml"])
    assert deployed == source


def test_agentops_configmap_matches_the_budget_source_file():
    resources = load_resources()
    configmap = next(
        item for item in resources
        if item["kind"] == "ConfigMap" and item["metadata"]["name"] == "agentops-config"
    )

    source = yaml.safe_load((Path(__file__).parents[1] / "config" / "agentops.yaml").read_text())
    deployed = yaml.safe_load(configmap["data"]["agentops.yaml"])
    assert deployed == source


def test_egress_policy_keeps_public_internet_access_on_tools_only():
    policies = {
        item["metadata"]["name"]: item
        for item in load_resources()
        if item["kind"] == "NetworkPolicy"
    }

    default_deny = policies["default-deny-egress"]["spec"]
    assert default_deny["podSelector"] == {}
    assert default_deny["policyTypes"] == ["Egress"]
    assert "egress" not in default_deny

    tools_policy = policies["tools-internet-egress"]["spec"]
    assert tools_policy["podSelector"]["matchLabels"]["app"] == "tools"
    public_rules = [
        rule for rule in tools_policy["egress"]
        if any("ipBlock" in destination and destination["ipBlock"]["cidr"] == "0.0.0.0/0"
               for destination in rule.get("to", []))
    ]
    assert public_rules

    for name, policy in policies.items():
        if name == "tools-internet-egress":
            continue
        for rule in policy["spec"].get("egress", []):
            assert all("ipBlock" not in destination for destination in rule.get("to", []))


def test_deploy_script_renders_the_tag_before_applying_manifests():
    script = (Path(__file__).parents[1] / "scripts" / "deploy_k8s.sh").read_text()

    assert "kubectl kustomize k8s/base" in script
    assert 's#:IMAGE_TAG#:' in script
    assert "kubectl apply -f -" in script
    assert "kubectl set image" not in script


def test_postgres_initializes_local_path_volume_with_postgres_ownership():
    resources = load_resources()
    postgres = next(item for item in resources if item["kind"] == "StatefulSet")
    pod = postgres["spec"]["template"]["spec"]
    fix_permissions = next(item for item in pod["initContainers"] if item["name"] == "fix-data-permissions")

    assert fix_permissions["command"] == ["sh", "-c", "chown -R 70:70 /var/lib/postgresql/data"]
    assert fix_permissions["securityContext"]["runAsUser"] == 0
    assert fix_permissions["securityContext"]["capabilities"]["add"] == ["CHOWN"]
    assert pod["securityContext"]["runAsUser"] == 70
    assert pod["containers"][0]["securityContext"]["runAsNonRoot"] is True
