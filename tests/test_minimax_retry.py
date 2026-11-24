import json
from pathlib import Path
import shutil
import subprocess
import unittest

from evaluator import launch


HELPER = Path(launch.__file__).with_name("minimax_retry.mjs")
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node.js is required for MiniMax transport tests")
class RetryTransportTest(unittest.TestCase):
    def run_js(self, script):
        result = subprocess.run([NODE, "--input-type=module", "-e",
                                 f'import {{installRetry}} from {json.dumps(HELPER.as_uri())};\n' + script],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_http_recovery_budget_and_body_preservation(self):
        self.run_js("""
import assert from 'node:assert/strict';
const events = [], calls = [], waits = [];
const responses = [200, 502, 503, 200, 504];
const options = {method:'POST', body:JSON.stringify({model:'MiniMax-M3.1-Flash', messages:['exact prompt']})};
const fetch = installRetry({max_retries:2, model:'MiniMax-M3.1-Flash'}, e=>events.push(e),
    async (url, opts) => { calls.push(opts.body); return new Response('result', {status:responses.shift()}); },
    async ms => waits.push(ms));
const url = 'https://agent.minimax.cn/mavis/api/v1/llm/v1/messages';
assert.equal((await fetch(url, options)).status, 200);
let tools = 0;
tools++; // A completed tool remains outside the replayed HTTP request.
assert.equal((await fetch(url, options)).status, 200);
assert.equal((await fetch(url, options)).status, 504);
assert.equal(tools, 1);
assert.deepEqual(waits, [5000, 20000]);
assert(calls.every(body => body === options.body));
assert.equal(events.filter(e=>e.type==='request_retry').length, 2);
assert.equal(events.filter(e=>e.type==='exhausted').length, 1);
""")

    def test_no_retry_for_auth_other_endpoints_or_stream_failure(self):
        self.run_js("""
import assert from 'node:assert/strict';
let calls = 0;
const make = fn => installRetry({max_retries:2,model:'model'},()=>{},fn,
                               async()=>{throw Error('Unexpected wait');});
const opts = {method:'POST',body:JSON.stringify({model:'model'})};
for (const status of [400,401,403,429]) {
    const fetch = make(async()=>{calls++; return new Response('error',{status});});
    assert.equal((await fetch('https://api.minimax.io/anthropic/v1/messages',opts)).status,status);
}
for (const url of ['https://example.com/v1/messages','https://api.minimax.io/v1/files']) {
    assert.equal((await make(async()=>new Response('error',{status:502}))(url,opts)).status,502);
}
const fetch = make(async()=>new Response(new ReadableStream({
    start(c) { c.error(Error('stream broke')); }
}),{status:200}));
await assert.rejects((await fetch('https://api.minimax.io/v1/messages',opts)).text(),/stream broke/);
assert.equal(calls,4);
""")

    def test_cancelled_wait_stops_recovery(self):
        self.run_js("""
import assert from 'node:assert/strict';
import {setTimeout} from 'node:timers/promises';
const controller = new AbortController(), events = [];
let calls = 0;
const fetch = installRetry({max_retries:2,model:'model'},e=>events.push(e),
 async()=>{calls++; return new Response('error',{status:502});},setTimeout);
setImmediate(()=>controller.abort());
await assert.rejects(fetch('https://api.minimax.io/v1/messages',
 {method:'POST',body:'{"model":"model"}',signal:controller.signal}),{name:'AbortError'});
assert.equal(calls,1);
assert(events.some(e=>e.type==='wait_finished'));
assert(!events.some(e=>e.type==='request_retry'));
""")

    def test_pinned_mcode_native_client_preserves_completed_tool_result(self):
        package = (Path.home() / ".local/share/evaluator/runtimes/"
                   "prepared-minimax-354655251840fe36/lib/mcode")
        if not (package / "chunks/anthropic-RZKMWC2L.js").is_file():
            self.skipTest("Prepared MCode 0.7.9 is required for the optional native client check")
        result = subprocess.run([NODE, str(Path(__file__).with_name("native_minimax_retry.mjs")), str(package)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_configuration_rejects_unsupported_invocations(self):
        argv = ["mcode", "exec", "--permission", "full", "{prompt}"]
        config = {"minimax_retry": {"max_retries": 2}}
        self.assertEqual(launch.retry_policy(config, "minimax", argv, "argument", "minimax/model"),
                         {"max_retries": 2, "model": "model"})
        for runner, command, delivery, policy in (
                ("codex", argv, "argument", config),
                ("minimax", ["wrapper"], "argument", config),
                ("minimax", argv, "stdin", config),
                ("minimax", argv, "argument", {"minimax_retry": {"max_retries": True}})):
            with self.assertRaises(ValueError):
                launch.retry_policy(policy, runner, command, delivery, "model")
