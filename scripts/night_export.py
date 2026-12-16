"""Create and cold-load a dual-copy research bundle with no deployment side effects."""

import json
import sys
import zipfile
from io import BytesIO
from pathlib import Path

from r40_ops import DIRS, encode, exclusive, guard, pair, read
from r40_plan import require, sha


def export() -> None:
    guard(180)
    with exclusive(DIRS[0] / "controller.lock"):
        require(json.loads(read("FCT/verified.json"))["replays"] == 11520, "review")
        manifest = read("FCT/study/N.json")
        files = {"N.json": manifest}
        for i, (p, h) in enumerate(json.loads(manifest)["members"], 1):
            b = read(p)
            require(sha(b) == h, "member")
            files[f"L{i}.pt"] = b
        for script in (
            "night_ensemble",
            "sprint_features",
            "sprint_inference",
            "full_evolver_policy",
        ):
            files[script + ".py"] = Path("scripts/" + script + ".py").read_bytes()
        files["README.md"] = b"""# N research inference
Use the project Python environment, repository source src/ at 8d338a3
and this extracted directory on PYTHONPATH.
Use a clean CPU inference process. No server or simulator changes are needed.

~~~python
from pathlib import Path
import torch
import night_ensemble
torch.set_num_threads(1)
agent = night_ensemble.NightEnsemble(Path(night_ensemble.__file__).parent)
# On a live PuertoRicoEnv decision for this seat, including bounded micro choices
# env.step(agent.act_env(env))
~~~

N.json preserves the original study-relative source paths.
Local files are L1.pt, L2.pt, L3.pt in that order.
Equal mean of three legal-action probability vectors, double precision softmax,
lowest legal ID breaks ties.
Only load the verified members.
This is a research candidate with no training state or opponent assets.
"""
        files["sha256.json"] = encode({k: sha(v) for k, v in files.items()})
        buf = BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for name, b in files.items():
                z.writestr(zipfile.ZipInfo(name), b, compress_type=zipfile.ZIP_DEFLATED)
                pair("N_research/" + name, b)
        digest = pair("N_research.zip", buf.getvalue())
        with zipfile.ZipFile(BytesIO(read("N_research.zip"))) as z:
            require(z.testzip() is None and all(z.read(k) == v for k, v in files.items()), "zip")
        folder = DIRS[1] / "N_research"
        sys.path.insert(0, str(folder))
        import torch

        import night_ensemble as mod

        torch.set_num_threads(1)
        require(Path(mod.__file__).samefile(folder / "night_ensemble.py"), "cold loader")
        agent = mod.NightEnsemble(folder)
        from full_evolver_policy import micro_ids
        from puerto_rico.core.replay import action_from_dict, state_hash
        from puerto_rico.rl.env import PuertoRicoEnv
        from r40_session import load

        class Env(PuertoRicoEnv):
            def _metadata(self) -> dict:
                return {}

        counts = []
        for i in range(4):
            g = load(f"FCT/study/A/N/{i:04}")
            e = Env()
            e.reset(seed=g["spec"]["seed"])
            count = 0
            for obj in g["actions"]:
                a = action_from_dict(obj)
                e.action_mask()
                for move in micro_ids(e._micro, a):
                    if e.agent_selection == i:
                        require(agent.act_env(e) == move, "cold inference")
                        count += 1
                    e.step(move)
            require(state_hash(e.state) == g["state_hash"], "hash")
            counts.append(count)
        pair("N_cold.json", encode(dict(sha=digest, counts=counts)))
        print(digest, counts)


if __name__ == "__main__":
    export()
