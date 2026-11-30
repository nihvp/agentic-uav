import numpy as np

from agentic_uav.experiment.make_ihram_person import cloth_mask, recolour, rewrite_text
from agentic_uav.experiment.scenes import Person
from agentic_uav.experiment.spawn import FUEL_PERSON_URI, IHRAM_PERSON_URI, default_person_uri, person_sdf


def test_rewrite_points_fuel_references_at_local_copy():
    sdf = ('<model name="Standing person"><link><visual><geometry><mesh>'
           '<uri>https://fuel.gazebosim.org/1.0/OpenRobotics/models/Standing person/3/files/meshes/standing.dae</uri>'
           '</mesh></geometry></visual></link></model>')
    out = rewrite_text(sdf, "Standing person", "ihram_person")
    assert '<model name="ihram_person"' in out
    assert "<uri>model://ihram_person/meshes/standing.dae</uri>" in out
    assert "Standing person" not in out
    cfg = "<model><name>Standing person</name></model>"
    assert rewrite_text(cfg, "Standing person", "ihram_person") == "<model><name>ihram_person</name></model>"
    assert rewrite_text("model://Standing person/x.png", "Standing person", "ihram_person") == \
        "model://ihram_person/x.png"


def _bgr(rgb):
    return np.full((20, 20, 3), rgb[::-1], np.uint8)


def test_recolour_whitens_clothes_keeps_skin_and_hair():
    denim, shirt, skin, hair = _bgr((50, 80, 140)), _bgr((215, 215, 215)), _bgr((200, 150, 120)), _bgr((30, 25, 20))
    img = np.hstack([denim, shirt, skin, hair])
    out, mask = recolour(img)
    assert mask[:, :20].all() and mask[:, 20:40].all()        # clothes
    assert not mask[:, 40:60].any() and not mask[:, 60:].any()  # skin, hair
    assert out[:, :40].min() >= 140 and np.ptp(out[10, 5].astype(int)) < 15   # near-white, grey
    assert (out[:, 40:] == img[:, 40:]).all()


def test_cloth_mask_keeps_dark_denim_as_cloth():
    dark_denim = _bgr((20, 30, 70))
    assert cloth_mask(dark_denim).all()


def test_spawner_uses_ihram_person_only_in_hajj_world():
    assert default_person_uri("hajj_sar") == IHRAM_PERSON_URI
    assert default_person_uri("search_and_rescue") == FUEL_PERSON_URI
    p = Person("exp01_p1", "standing", 1.0, 2.0, 0.0)
    assert "<uri>model://ihram_person</uri>" in person_sdf(p, IHRAM_PERSON_URI)


def test_normal_maps_and_named_non_cloth_textures_are_kept():
    from agentic_uav.experiment.make_ihram_person import is_normal_map, texture_is_cloth
    normal = _bgr((128, 128, 255))
    assert is_normal_map(normal)
    assert not texture_is_cloth("textures/body_n.png", normal)
    denim = _bgr((50, 80, 140))
    assert texture_is_cloth("textures/pants.png", denim)
    assert not texture_is_cloth("textures/hair_diffuse.png", denim)      # by name
    speckled_hair = np.hstack([_bgr((30, 25, 20))] * 3 + [_bgr((170, 165, 160))])
    assert not texture_is_cloth("textures/t1.png", speckled_hair)         # mostly dark
    assert not cloth_mask(_bgr((40, 110, 60))).any()                       # green iris


def test_localise_refs_points_mesh_and_textures_at_local_files(tmp_path):
    from agentic_uav.experiment.make_ihram_person import localise_refs
    dest = tmp_path / "ihram_person"
    (dest / "meshes").mkdir(parents=True)
    (dest / "materials" / "textures").mkdir(parents=True)
    mesh = dest / "meshes" / "standing.dae"
    tex = dest / "materials" / "textures" / "Pants Diffuse.png"
    mesh.write_text(""); tex.write_bytes(b"")
    files = {p.name.lower(): str(p) for p in (mesh, tex)}
    sdf = "<uri>model://standing_person/meshes/standing.dae</uri><uri>model://other/x.dae</uri>"
    out, ch = localise_refs(sdf, "sdf", str(dest), str(dest), files, "ihram_person")
    assert "<uri>model://ihram_person/meshes/standing.dae</uri>" in out
    assert "<uri>model://other/x.dae</uri>" in out and len(ch) == 1
    dae = "<init_from>https://fuel.example/files/materials/textures/Pants%20Diffuse.png</init_from>"
    out, _ = localise_refs(dae, "dae", str(dest / "meshes"), str(dest), files, "ihram_person")
    assert out == "<init_from>../materials/textures/Pants Diffuse.png</init_from>"
    ok = "<init_from>../materials/textures/Pants Diffuse.png</init_from>"
    assert localise_refs(ok, "dae", str(dest / "meshes"), str(dest), files, "ihram_person")[0] == ok
