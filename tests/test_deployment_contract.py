"""Deployment preparation rejects unsafe targets/digests and missing identity."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('desk_preflight',ROOT/'ops/preflight.py');preflight=importlib.util.module_from_spec(spec);spec.loader.exec_module(preflight)


class DeploymentContract(unittest.TestCase):
    def value(self):return {'subscription':preflight.SUBSCRIPTION,'resource_group':preflight.GROUP,'location':'eastus',
        'public_host':'sugan-desk-review.eastus.cloudapp.azure.com','image':'sha256:'+'a'*64,'postgres_image':'pgvector/pgvector@sha256:'+'b'*64,
        'redis_image':'redis@sha256:'+'c'*64,'caddy_image':'caddy@sha256:'+'d'*64,'state_root':'/srv/sugan-desk/state',
        'secrets_root':'/run/sugan-desk/secrets','foundry_endpoint':'https://sugan-desk-ai.services.ai.azure.com/openai/v1','foundry_deployment':'sugan-kimi-k31'}
    def test_target_and_immutable_image_guards_are_closed(self):
        self.assertEqual(preflight.public_config(self.value())['location'],'eastus')
        for key,value in [('subscription','other'),('resource_group','unrelated'),('image','app:latest'),('public_host','attacker.example'),('state_root','/srv/sugan-desk/../../home'),('secrets_root','/tmp/shared'),('foundry_endpoint','https://attacker.example'),('foundry_deployment','other')]:
            with self.subTest(key=key),self.assertRaises(ValueError):preflight.public_config({**self.value(),key:value})
    def test_missing_secret_and_entra_setup_never_become_ready_or_echo_values(self):
        with tempfile.TemporaryDirectory() as directory:
            result=preflight.inspect(self.value(),secret_root=directory)
        self.assertFalse(result['configuration_valid']);self.assertFalse(result['azure_deployed'])
        self.assertTrue(result['external_gates']);self.assertGreater(len(result['blockers']),5)
    def test_build_context_excludes_private_roots_and_never_copies_repository_wholesale(self):
        docker=(ROOT/'ops/Dockerfile').read_text();ignore=(ROOT/'.dockerignore').read_text()
        self.assertNotIn('COPY . ',docker);self.assertNotIn('ADD . ',docker)
        for name in ('**/.env','**/*.env','**/*.pem','**/credentials','**/.local-review/**'):self.assertIn(name,ignore)
        self.assertIn('--network none', (ROOT/'ops/start.sh').read_text())
        self.assertIn('--pull never',(ROOT/'ops/start.sh').read_text())


if __name__=='__main__':unittest.main()
