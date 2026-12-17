"""Stage-4 durability and state transfer: run N oracle4 steps, then (mode kill) SIGKILL the container and start it again,
or (mode export) export, reset to an empty state, import, and (both) compare every read against the model and replay every
earlier request with its key.  usage: rt5.py URL SEED STEPS MODE CONTAINER"""
import sys, os, json, subprocess, time, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle4 as O
import argparse
url, seed, steps, mode, cont = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
a = argparse.Namespace(url=url, seed=seed, steps=steps, restart_cmd=None, restart_every=0)
r = O.Runner(a)
r.setup()
for i in range(steps):
    r.step()
print('steps done', r.nreq, 'requests; accepted', len(r.m.log))
def wait():
    for _ in range(60):
        try:
            if r.h.get('/health').status_code == 200:
                return
        except Exception:
            pass
        time.sleep(1)
    print('service did not come back'); sys.exit(2)
if mode == 'kill':
    # a burst of writes, kill straight after the last answer
    for i in range(30):
        r.step()
    subprocess.run(['docker', 'kill', '-s', 'KILL', cont], check=True, capture_output=True)
    subprocess.run(['docker', 'start', cont], check=True, capture_output=True)
    wait()
else:
    st, doc = r.call('GET', '/_test/export', 'tk-ops')
    assert st == 200, st
    raw1 = json.dumps(doc, sort_keys=True)
    print('export size', len(raw1))
    st, _ = r.call('POST', '/_test/reset', None, dict(teams=[dict(team_id='x', token='xx')], deployments=[], feed_token='1f', scanner_token='1s', ops_token='1o'))
    assert st == 204
    t = time.time()
    st, j = r.call('POST', '/_test/import', None, doc)
    print('import', st, '%.2fs' % (time.time() - t), str(j)[:100])
    assert st == 204, (st, j)
    st, doc2 = r.call('GET', '/_test/export', 'tk-ops')
    print('second export equal:', json.dumps(doc2, sort_keys=True) == raw1)
for i in range(60):
    r.s_reads()
print('reads ok; replaying', len(r.keys), 'requests with their keys')
n = 0
for (caller, path, body, key, st0, j0) in r.keys:
    st, j = r.call('POST', path, r.tk(caller), body, key)
    if (st, j) != (st0, j0):
        r.fail('replay after ' + mode, [st0, j0], [st, j])
    n += 1
print('replays equal:', n)
# the service continues: a few more steps
for i in range(100):
    r.step()
print('OK', mode)
