import json

import numpy as np
import pytest
from PIL import Image

from vizier.kit import cli, imgio, measure, schema, views
from vizier.kit.render import catmull, render_doc

W, H = 200, 120
NAVY = (1, 5, 21)


def frame(strokes, background=None, layers=None):
    doc = {"canvas": {"width": W, "height": H, "background": background}, "strokes": strokes}
    if layers:
        doc["layers"] = layers
    return doc


def line(id, points, **extra):
    return {"id": id, "kind": "line", "points": points, "width": 6, "taper": [1, 1], **extra}


def flat_style():
    return {"colors": {"ink": [200, 40, 40]}, "color": "ink", "grain": {"lo": 1, "amt": 0}, "fill_grain": {"lo": 1, "amt": 0}}


def render(doc):
    doc = {**doc, "style": flat_style()}
    schema.validate(doc)
    rgba, background, report = render_doc(doc)
    return rgba, background, report


def test_background_detection():
    transparent = np.zeros((H, W, 4), np.uint8)
    transparent[40:50, 20:180] = (37, 0, 25, 255)
    assert imgio.detect_background(transparent).transparent
    opaque = np.zeros((H, W, 4), np.uint8)
    opaque[...] = (*NAVY, 255)
    opaque[40:50, 20:180, :3] = (175, 35, 192)
    assert imgio.detect_background(opaque).color == NAVY
    assert imgio.ink_mask(opaque, imgio.Background(NAVY)).sum() == 10 * 160


def test_catmull_passes_through_points():
    pts = [[10, 10], [60, 80], [120, 20], [190, 100]]
    curve = catmull(pts)
    for p in pts:
        assert np.linalg.norm(curve - p, axis=1).min() < 1e-6


def test_line_renders_at_its_coordinates_on_transparent_canvas():
    rgba, background, _ = render(frame([line("a", [[20, 60], [180, 60]])]))
    assert background.transparent
    assert rgba[60, 100, 3] == 255 and tuple(rgba[60, 100, :3]) == (200, 40, 40)
    assert rgba[58, 100, 3] > 200 and rgba[62, 100, 3] > 200 and rgba[54, 100, 3] == 0 and rgba[66, 100, 3] == 0
    assert abs(int(rgba[57, 100, 3]) - int(rgba[63, 100, 3])) <= 2  # symmetric about y=60
    assert rgba[10, 10, 3] == 0


def test_opaque_background_and_fill():
    doc = frame([{"id": "f", "kind": "fill", "points": [[50, 30], [150, 30], [150, 90], [50, 90]], "smooth": False}], background=list(NAVY))
    rgba, background, _ = render(doc)
    assert background.color == NAVY
    assert tuple(rgba[5, 5, :3]) == NAVY and rgba[5, 5, 3] == 255
    assert tuple(rgba[60, 100, :3]) == (200, 40, 40)


def test_clip_behind_line_hides_one_side():
    strokes = [
        line("tail", [[20, 60], [180, 60]], z=1, clip_behind="neck", clip_side="right"),
        line("neck", [[100, 10], [100, 110]], z=2, color=[0, 0, 255]),
    ]
    rgba, _, _ = render(frame(strokes))
    assert rgba[60, 50, 3] == 255          # left of the neck: tail shows
    assert rgba[60, 150, 3] == 0           # right of the neck: tail hidden
    assert tuple(rgba[60, 100, :3]) == (0, 0, 255)  # neck drawn on top


def test_clip_behind_fill_hides_inside():
    strokes = [
        line("tail", [[20, 60], [180, 60]], z=1, clip_behind={"poly": [[80, 20], [120, 20], [120, 100], [80, 100]]}),
    ]
    rgba, _, _ = render(frame(strokes))
    assert rgba[60, 100, 3] == 0 and rgba[60, 40, 3] == 255 and rgba[60, 160, 3] == 255


def test_edge_rough_only_moves_the_edge():
    doc = frame([line("a", [[20, 60], [180, 60]], width=20, edge_rough=2)])
    rgba, _, _ = render(doc)
    alpha = rgba[..., 3]
    assert alpha[55:66, 40:160].min() == 255   # no holes inside the stroke
    assert alpha[:40].max() == 0 and alpha[80:].max() == 0  # no specks away from it
    edge = alpha[48:53, 40:160]
    assert edge.min() < 60 and edge.max() > 200  # the edge itself is ragged


def test_z_order():
    strokes = [line("front", [[20, 60], [180, 60]], z=5, color=[0, 255, 0]), line("back", [[100, 10], [100, 110]], z=1)]
    rgba, _, _ = render(frame(strokes))
    assert tuple(rgba[60, 100, :3]) == (0, 255, 0)


def test_validation_reports_problems():
    doc = frame([
        line("a", [[20, 60], [180, 60]], clip_behind="b"),
        line("b", [[100, 10], [100, 110]]),
        line("b", [[10, 10], [20, 20]]),
        line("c", [[1, 1], [2, 2]], clip_behind="missing"),
    ])
    found = "\n".join(schema.problems(doc))
    assert "used more than once" in found
    assert "which side" in found
    assert "unknown stroke 'missing'" in found
    assert schema.problems({"canvas": {"width": 10}})  # schema-level error


@pytest.fixture
def key_png(tmp_path):
    """A transparent key: a horizontal body line and a vertical tail."""
    arr = np.zeros((H, W, 4), np.uint8)
    arr[58:63, 20:180] = (37, 0, 25, 255)
    arr[10:58, 150:156] = (37, 0, 25, 255)
    path = tmp_path / "key.png"
    Image.fromarray(arr, "RGBA").save(path)
    return path


def test_raster_layer_reuses_pixels_exactly_and_erases(key_png):
    layer = {"type": "raster", "source": str(key_png), "erase": [[140, 0, 170, 58]]}
    rgba, _, report = render(frame([], layers=[layer]))
    key = imgio.load_rgba(key_png)
    assert np.array_equal(rgba[58:63], key[58:63])  # body untouched, pixel for pixel
    assert rgba[10:58, 150:156, 3].max() == 0       # tail gone
    assert report["removed_ink"].sum() == 48 * 6


def test_raster_drop_faint_keeps_stroke_bodies_and_their_soft_edges(tmp_path):
    arr = np.zeros((H, W, 4), np.uint8)
    arr[..., :3] = (88, 141, 243)
    arr[40:52, 20:180, 3] = 255   # a solid stroke
    arr[38:40, 20:180, 3] = 60    # its soft edge
    arr[80:83, 20:180, 3] = 50    # a faint construction line
    arr[100:103, 30:33, 3] = 255  # a speck
    arr[10:12, 20:180, 3] = 255   # a solid hairline
    arr[arr[..., 3] == 0] = 0
    path = tmp_path / "rough.png"
    Image.fromarray(arr, "RGBA").save(path)

    layer = {"type": "raster", "source": str(path), "drop_faint": {"min_area": 100}}
    rgba, _, report = render(frame([], layers=[layer]))
    assert np.array_equal(rgba[38:52], arr[38:52])   # stroke and soft edge, pixel for pixel
    assert np.array_equal(rgba[10:12], arr[10:12])   # hairline kept by default
    assert rgba[80:83, :, 3].max() == 0 and rgba[100:103, :, 3].max() == 0
    assert report["removed_ink"].sum() == 3 * 160 + 9

    layer["drop_faint"]["min_width"] = 5
    rgba, _, _ = render(frame([], layers=[layer]))
    assert rgba[10:12, :, 3].max() == 0              # hairline dropped
    assert np.array_equal(rgba[38:52], arr[38:52])

    plain, _, _ = render(frame([], layers=[{"type": "raster", "source": str(path)}]))
    assert np.array_equal(plain, arr)                # without the option nothing changes


def test_removed_ink_ignores_ink_another_layer_of_the_same_key_kept(key_png):
    split = [{"type": "raster", "source": str(key_png), "erase": [[140, 0, 170, 58]]},
             {"type": "raster", "source": str(key_png), "keep": [[140, 0, 170, 40]]}]
    rgba, _, report = render(frame([], layers=split))
    assert rgba[10:40, 150:156, 3].min() == 255      # upper tail comes from the second layer
    assert report["removed_ink"].sum() == 18 * 6     # only the lower tail is really gone


def test_raster_fill_gaps_closes_streaks_inside_fills_only(tmp_path):
    arr = np.zeros((H, W, 4), np.uint8)
    arr[20:100, 20:100] = (88, 141, 243, 255)   # a filled area
    arr[58:61, 30:90, 3] = 40                   # a thin streak in it
    arr[30:34, 40:44, 3] = 0                    # a pinhole
    arr[40:48, 120:190] = (88, 141, 243, 255)   # a line
    arr[43:45, 130:180, 3] = 90                 # grain inside the line
    path = tmp_path / "scratchy.png"
    Image.fromarray(arr, "RGBA").save(path)

    layer = {"type": "raster", "source": str(path), "fill_gaps": {"max_width": 6, "min_body": 30}}
    rgba, _, report = render(frame([], layers=[layer]))
    assert (rgba[20:100, 20:100] == (88, 141, 243, 255)).all()    # fill is solid, in the ink color
    assert np.array_equal(rgba[:, 110:], arr[:, 110:])            # the line keeps its grain
    assert rgba[:, :20, 3].max() == 0 and rgba[100:, :, 3].max() == 0   # nothing grew outside the fill
    assert report["removed_ink"].sum() == 0


def test_raster_recolor(key_png):
    layer = {"type": "raster", "source": str(key_png), "recolor": [209, 72, 40]}
    rgba, _, _ = render(frame([], layers=[layer]))
    assert tuple(rgba[60, 100]) == (209, 72, 40, 255)


def test_measure_runs(key_png):
    _, results = measure.measure(key_png, rows=[30, 60, 100])
    assert results[0]["runs"] == [{"start": 150, "end": 155, "center": 152.5, "width": 6, "rgb": [37, 0, 25]}]
    assert results[1]["runs"][0]["start"] == 20 and results[1]["runs"][0]["end"] == 179
    assert results[2]["runs"] == []
    assert measure.parse_positions("5,10:20:5") == [5, 10, 15]


def test_overlay_mismatch_and_absolute_labels(key_png, tmp_path):
    shifted = np.roll(imgio.load_rgba(key_png), 12, axis=0)
    other = tmp_path / "shifted.png"
    Image.fromarray(shifted, "RGBA").save(other)
    text = views.overlay(key_png, other, tmp_path / "o.png", crop=(100, 0, 200, 120))
    assert "crop offset=(100,0)" in text
    cov = imgio.coverage(imgio.load_rgba(key_png), imgio.Background(None))
    assert views.mismatch(cov, cov)["candidate_only"] == 0.0
    assert views.mismatch(cov, np.roll(cov, 12, axis=0))["candidate_only"] > 0.3


def test_cli_end_to_end(key_png, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    doc = frame([line("a", [[20, 30], [180, 30]])], layers=[{"type": "raster", "source": "key.png"}])
    doc["style"] = flat_style()
    (tmp_path / "f.json").write_text(json.dumps(doc))
    for argv in (
        ["ingest", "key.png", "--style-out", "style.json"],
        ["view", "key.png", "--crop", "0", "0", "100", "100"],
        ["render", "f.json", "-o", "out/f.png"],
        ["points", "f.json"],
        ["overlay", "key.png", "out/f.png"],
        ["onion", "key.png", "out/f.png", "key.png"],
        ["reuse", "key.png", "--erase", "140", "0", "170", "58"],
        ["preview", "key.png", "out/f.png", "--durations", "300,100"],
        ["sheet", "key.png", "out/f.png"],
        ["measure", "out/f.png", "--cols", "100"],
    ):
        assert cli.main(argv) == 0, argv
    out = capsys.readouterr().out
    assert "y=27-33 (center 30," in out  # the rendered stroke, measured back at its coordinates
    assert Image.open(tmp_path / "out/f.png").mode == "RGBA"
    assert cli.main(["render", "missing.json"]) == 1


def test_runner_prepare_and_prompt(key_png, tmp_path, capsys):
    from vizier import run

    assert run.main(["--prepare", "--keys", str(key_png), "--instruction", "one in-between", "--jobs-dir", str(tmp_path / "jobs"), "--job-id", "j"]) == 0
    job = tmp_path / "jobs" / "j"
    assert "job folder:" in capsys.readouterr().out
    assert (job / "input" / "key.png").is_file() and not (job / "input" / "key.png").stat().st_mode & 0o222
    assert all((job / d).is_dir() for d in ("work", "frames", "out"))
    assert run.main(["--prepare", "--keys", str(key_png), "--instruction", "x", "--jobs-dir", str(tmp_path / "jobs"), "--job-id", "j"]) == 2

    prompt = run.build_prompt(job, ["key.png"], "one in-between", 1, interactive=False)
    assert "${CLAUDE_SKILL_DIR}" not in prompt and "$ARGUMENTS" not in prompt and not prompt.lstrip().startswith("---")
    assert "## Improving the tools" in prompt and "## Stroke document" in prompt and str(run.REPO) in prompt


def test_runner_reports_tool_changes():
    from vizier import run

    before = {"vizier/kit/a.py": "1", "tests/t.py": "1", "vizier/kit/gone.py": "1"}
    after = {"vizier/kit/a.py": "2", "tests/t.py": "1", "vizier/kit/new.py": "1"}
    assert run.tool_changes(before, after) == ["added vizier/kit/new.py", "modified vizier/kit/a.py", "removed vizier/kit/gone.py"]
    assert "vizier/kit/render.py" in run.tool_snapshot() and ".claude/skills/inbetween/SKILL.md" in run.tool_snapshot()


def test_propose_sends_each_tool_change_as_its_own_patch(tmp_path, monkeypatch):
    import importlib.util
    import subprocess

    from vizier import propose, run

    spec = importlib.util.spec_from_file_location("kit_change_to_pr", run.REPO / ".github/scripts/kit_change_to_pr.py")
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    assert (server.PREFIX, server.PAYLOAD, server.BEGIN, server.END) == (propose.PREFIX, propose.PAYLOAD, propose.BEGIN, propose.END)

    def git(*args, cwd):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                              cwd=cwd, check=True, capture_output=True, text=True).stdout

    origin, repo, job = tmp_path / "origin.git", tmp_path / "repo", tmp_path / "jobs" / "j1"
    git("init", "-q", "--bare", "-b", "main", str(origin), cwd=tmp_path)
    git("clone", "-q", str(origin), str(repo), cwd=tmp_path)
    for path, text in {"vizier/kit/a.py": "a = 1\n", "vizier/kit/gone.py": "x\n", "tests/t.py": "one\ntwo\nthree\n",
                       ".claude/skills/s/SKILL.md": "skill\n", "notes.txt": "mine\n"}.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text)
    git("add", "-A", cwd=repo)
    git("commit", "-q", "-m", "init", cwd=repo)
    git("push", "-q", "origin", "HEAD:main", cwd=repo)
    git("checkout", "-q", "-b", "my-work", cwd=repo)
    sent = []
    monkeypatch.setattr(propose, "open_issue", lambda repo, title, body: sent.append((title, body)) or f"https://github.com/o/r/issues/{6 + len(sent)}")
    monkeypatch.delenv(run.NO_PR_ENV, raising=False)

    job.mkdir(parents=True)
    run.save_snapshot(job, repo)
    assert propose.propose(job, repo=repo, tests=(True, "ok"))["status"] == "no_changes"

    # first change: touches three kit files and a test; a file outside the tool folders is not part of it
    (repo / "vizier/kit/a.py").write_text("a = 2\n")
    (repo / "vizier/kit/new.py").write_text("new\n")
    (repo / "vizier/kit/gone.py").unlink()
    (repo / "tests/t.py").write_text("one\ntwo\nthree\nfour\n")
    (repo / "notes.txt").write_text("not a tool file\n")
    status_before = git("status", "--porcelain", cwd=repo)
    failing = propose.propose(job, repo=repo, tests=(False, "1 failed"))
    assert failing["status"] == "skipped" and "1 failed" in failing["reason"]
    monkeypatch.setenv(run.NO_PR_ENV, "1")
    assert propose.propose(job, repo=repo, tests=(True, "ok"))["status"] == "skipped"
    monkeypatch.delenv(run.NO_PR_ENV)
    dry = propose.propose(job, "Fix a", "a was wrong", dry_run=True, repo=repo, tests=(True, "ok"))
    assert dry["status"] == "dry_run" and not sent
    first = propose.propose(job, "Fix a", "a was wrong", repo=repo, tests=(True, "ok"))
    assert first["status"] == "opened" and first["url"].endswith("/issues/7") and not first["waits"]
    assert first["changes"] == ["added vizier/kit/new.py", "modified tests/t.py", "modified vizier/kit/a.py", "removed vizier/kit/gone.py"]
    assert sent[0][0] == "Fix a" and "a was wrong" in sent[0][1] and len(sent) == 1
    assert propose.propose(job, repo=repo, tests=(True, "ok"))["status"] == "no_changes"

    # second change: only the new edits, and it builds on the first (same lines of the test file)
    (repo / "tests/t.py").write_text("one\ntwo\nthree\nfour\nfive\n")
    second = propose.propose(job, "Add five", "needed", repo=repo, tests=(True, "ok"))
    assert second["status"] == "opened" and second["changes"] == ["modified tests/t.py"] and second["waits"]
    assert "#7" in sent[1][1] and "once they are merged" in sent[1][1]
    assert [p["title"] for p in propose.proposals(job)] == ["Fix a", "Add five"]
    # the checkout is exactly as the agent left it: same branch, same uncommitted files, nothing staged
    assert git("branch", "--show-current", cwd=repo).strip() == "my-work"
    assert git("status", "--porcelain", cwd=repo).replace(" M tests/t.py\n", "") == status_before.replace(" M tests/t.py\n", "")

    # the repo's side: the first issue applies to main, the second waits until the first is merged
    patch1, patch2 = server.extract_patch(sent[0][1]), server.extract_patch(sent[1][1])
    assert patch1 == (job / "tool_changes" / "01.patch").read_bytes() and b"notes.txt" not in patch1
    tree1 = server.apply_patch("origin/main", patch1, cwd=repo)
    assert git("show", f"{tree1}:vizier/kit/a.py", cwd=repo) == "a = 2\n"
    assert "gone.py" not in git("ls-tree", "-r", "--name-only", tree1, cwd=repo)
    assert server.apply_patch("origin/main", patch2, cwd=repo) is None
    merged = git("commit-tree", tree1, "-p", "origin/main", "-m", "first", cwd=repo).strip()
    tree2 = server.apply_patch(merged, patch2, cwd=repo)
    assert git("show", f"{tree2}:tests/t.py", cwd=repo) == "one\ntwo\nthree\nfour\nfive\n"

    # the repo's side refuses anything that is not a patch to the tool files
    def issue_with(patch):
        return propose.issue_body("", [], "", [], True, patch)

    with pytest.raises(server.Reject):
        server.extract_patch("no patch here")
    with pytest.raises(server.Reject):
        server.extract_patch(f"{propose.BEGIN}\nnot base64!\n{propose.END}")
    outside = git("diff", "HEAD", "--", "notes.txt", cwd=repo).encode()
    assert b"notes.txt" in outside
    with pytest.raises(server.Reject):
        server.extract_patch(issue_with(outside))
    disguised = outside.replace(b"diff --git a/notes.txt b/notes.txt", b"diff --git a/tests/t.py b/tests/t.py")
    with pytest.raises(server.Reject):  # the header lies about the path; what the patch really changed is what counts
        server.apply_patch("origin/main", server.extract_patch(issue_with(disguised)), cwd=repo)
    link = b"diff --git a/tests/l b/tests/l\nnew file mode 120000\n--- /dev/null\n+++ b/tests/l\n@@ -0,0 +1 @@\n+/etc/passwd\n\\ No newline at end of file\n"
    with pytest.raises(server.Reject):
        server.apply_patch("origin/main", server.extract_patch(issue_with(link)), cwd=repo)


def test_layers_splits_a_psd_in_back_to_front_order(tmp_path):
    from psd_tools import PSDImage

    psd = PSDImage.new("RGBA", (W, H))
    red = Image.new("RGBA", (40, 20), (200, 0, 0, 255))
    blue = Image.new("RGBA", (30, 30), (0, 0, 200, 255))
    psd.create_pixel_layer(red, name="Layer 1", top=50, left=10)
    group = psd.create_group(name="palm")
    inner = psd.create_pixel_layer(blue, name="Layer 1", top=-10, left=W - 20)  # hangs off the canvas
    group.append(inner)
    group.opacity = 128
    inner.visible = False
    path = tmp_path / "art.psd"
    psd.save(path)

    out = tmp_path / "layers"
    assert cli.main(["layers", str(path), "-o", str(out)]) == 0
    index = json.loads((out / "index.json").read_text())
    assert index["canvas"] == {"width": W, "height": H}
    back, front = index["layers"]
    assert (back["id"], back["group"], back["visible"], back["bbox"]) == ("0", "", True, [10, 50, 50, 70])
    assert (front["id"], front["group"], front["visible"], front["bbox"]) == ("1_0", "palm", False, [W - 20, 0, W, 20])
    a, b = imgio.load_rgba(out / "0.png"), imgio.load_rgba(out / "1_0.png")
    assert a.shape == (H, W, 4) and tuple(a[60, 30]) == (200, 0, 0, 255) and a[60, 60, 3] == 0
    assert tuple(b[5, W - 5, :3]) == (0, 0, 200) and abs(int(b[5, W - 5, 3]) - 128) <= 1  # the group's opacity is applied
    assert (out / "sheet.png").exists()


def test_layers_reports_a_missing_file(tmp_path, capsys):
    assert cli.main(["layers", str(tmp_path / "none.psd")]) == 1
    assert "no such file" in capsys.readouterr().err


def test_psd_round_trips_frames_as_real_transparent_layers(tmp_path):
    from psd_tools import PSDImage

    paths = []
    for i, color in enumerate([(253, 154, 68, 255), (250, 234, 222, 120)]):
        im = Image.new("RGBA", (W, H))
        im.paste(color, (20 + i * 30, 10, 60 + i * 30, 70))
        paths.append(str(tmp_path / f"f{i}.png"))
        im.save(paths[-1])
    Image.new("RGBA", (W, H)).save(tmp_path / "empty.png")
    paths.append(str(tmp_path / "empty.png"))
    out = tmp_path / "walk.psd"
    assert cli.main(["psd", *paths, "--background", "#000286", "--name", "Tiger", "-o", str(out)]) == 0
    layers = list(PSDImage.open(out))
    assert [x.name for x in layers] == ["Background", "Tiger 01", "Tiger 02", "Tiger 03"]
    assert not any(x.has_mask() for x in layers)  # alpha, not a mask
    assert layers[1].bbox == (20, 10, 60, 70) and layers[2].topil().getpixel((0, 0)) == (250, 234, 222, 120)


def test_psd_converts_frames_to_the_matched_profile(tmp_path):
    from PIL import ImageCms
    from psd_tools import PSDImage
    from psd_tools.constants import Resource
    from psd_tools.psd.image_resources import ImageResource

    Image.new("RGBA", (W, H), (250, 120, 60, 255)).save(tmp_path / "f.png")
    lab = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
    theirs = PSDImage.new("RGBA", (W, H))
    theirs.create_pixel_layer(Image.new("RGBA", (4, 4), (1, 2, 3, 255)), name="a")
    theirs.image_resources[Resource.ICC_PROFILE] = ImageResource(key=Resource.ICC_PROFILE.value, data=lab.tobytes())
    theirs.save(tmp_path / "theirs.psd")
    out = tmp_path / "o.psd"
    assert cli.main(["psd", str(tmp_path / "f.png"), "--match", str(tmp_path / "theirs.psd"), "-o", str(out)]) == 0
    made = PSDImage.open(out)
    assert made.image_resources.get_data(Resource.ICC_PROFILE) == lab.tobytes()
    shown = made[0].topil().convert("RGB").getpixel((5, 5))  # as a color-managed app shows it
    assert max(abs(a - b) for a, b in zip(shown, (250, 120, 60))) <= 1


def test_psd_rejects_frames_of_different_sizes(tmp_path, capsys):
    Image.new("RGBA", (W, H)).save(tmp_path / "a.png")
    Image.new("RGBA", (W + 1, H)).save(tmp_path / "b.png")
    assert cli.main(["psd", str(tmp_path / "a.png"), str(tmp_path / "b.png"), "-o", str(tmp_path / "o.psd")]) == 1
    assert "first frame" in capsys.readouterr().err


def test_brush_is_wide_down_thin_along_the_nib_and_repeatable(tmp_path):
    def run(marks, name):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps({"canvas": {"width": W, "height": H}, "marks": marks}))
        assert cli.main(["brush", str(path), "-o", str(tmp_path / f"{name}.png")]) == 0
        return imgio.load_rgba(tmp_path / f"{name}.png")

    down = run([{"stroke": [[100, 20], [100, 100]], "width": 40, "color": [253, 154, 68], "seed": 3}], "down")
    along = run([{"stroke": [[40, 70], [160, 34]], "width": 40, "color": "#fd9a44", "seed": 3}], "along")
    assert 34 <= (down[60, :, 3] > 60).sum() <= 46
    assert (along[:, 100, 3] > 60).sum() < 14
    again = run([{"stroke": [[100, 20], [100, 100]], "width": 40, "color": [253, 154, 68], "seed": 3}], "again")
    assert (down == again).all()
    cut = run([{"stroke": [[100, 20], [100, 100]], "width": 40, "color": [0, 2, 134], "solid": True},
               {"cut": [[60, 50], [140, 50], [140, 110], [60, 110]], "smooth": False}], "cut")
    assert cut[80, 100, 3] == 0 and tuple(cut[35, 100, :3]) == (0, 2, 134)


def test_brush_names_the_bad_mark(tmp_path, capsys):
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"canvas": {"width": W, "height": H}, "marks": [{"stroke": [[0, 0], [9, 9]], "width": 5, "colour": 1}]}))
    assert cli.main(["brush", str(path)]) == 1
    assert "mark 0" in capsys.readouterr().err
