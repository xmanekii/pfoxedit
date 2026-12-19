"""ROM-independent checks for void annotation and unsafe destination opt-in."""
from PIL import Image
import pytest

from devtools.synthetic_rom import synthetic_rom
from pfox.rom.editor_core import EditorDocument, EditError
from pfox.rom.warp_logic import (_SIGNATURES, THRESHOLD_OFFSET, BASE_IMMEDIATE_OFFSET,
                                 validate_settings, undefined_destinations,
                                 WarpLogicError)
from pfox.support.void_geometry import (mark_void_tiles, void_thumbnail, VOID_PURPLE,
    VOID_V_PURPLE, VOID_V_SHADOW, valid_void_pairs, level_void_cells)


def test_individual_void_tiles_have_complete_outlines_and_centre_labels():
    image=Image.new('RGB',(48,16),(10,20,30))
    rendered=mark_void_tiles(image,((0,0),(16,0)))
    assert image.getpixel((0,0))==(10,20,30)
    # Two independent full outlines including their touching vertical edges.
    for x in (0,1,14,15,16,17,30,31):
        assert rendered.getpixel((x,2))==VOID_PURPLE
    for y in (0,1,14,15):
        assert rendered.getpixel((2,y))==VOID_PURPLE
        assert rendered.getpixel((18,y))==VOID_PURPLE
    # Letters alter the central pixels in *both* tiles, not the third tile.
    assert rendered.crop((3,3,13,13)).tobytes()!=image.crop((3,3,13,13)).tobytes()
    assert rendered.crop((19,3,29,13)).tobytes()!=image.crop((19,3,29,13)).tobytes()
    assert rendered.crop((32,0,48,16)).tobytes()==image.crop((32,0,48,16)).tobytes()
    thumb=void_thumbnail(image,((0,0),(16,0)),96,32,fractional=True)
    assert thumb.size==(96,32)
    assert thumb.getpixel((0,0))==VOID_PURPLE


def test_undefined_destinations_require_explicit_validator_opt_in():
    thresholds=(1,2,4,5,8,11,16)
    assert undefined_destinations(thresholds,0x16)==tuple((n,0x1D) for n in range(16,29))
    with pytest.raises(WarpLogicError,match='undefined level'):
        validate_settings(thresholds,0x16)
    assert validate_settings(thresholds,0x16,allow_undefined=True)==(thresholds,0x16)
    with pytest.raises(WarpLogicError,match='ascending'):
        validate_settings((1,3,2,4,5,8,11),0x16,allow_undefined=True)


def test_unsafe_void_rules_survive_undo_redo_and_rom_roundtrip(tmp_path):
    fixture=bytearray(synthetic_rom())
    # Synthetic ROM data is not playable. Add only the verified selector opcode
    # signature needed for editing the rule parameters in this unit test.
    for address,signature in _SIGNATURES:
        fixture[address:address+len(signature)]=signature
    fixture[0x2CA60]=7
    fixture[THRESHOLD_OFFSET:THRESHOLD_OFFSET+7]=bytes((1,2,4,5,8,11,16))
    fixture[BASE_IMMEDIATE_OFFSET]=0x15
    doc=EditorDocument(bytes(fixture))
    original=doc.build_rom()
    thresholds=(1,2,4,5,8,11,16)
    doc.update_warp_logic(thresholds,0x16)
    assert doc.warp_settings()==(thresholds,0x16)
    assert doc.undo() and doc.build_rom()==original
    assert doc.redo() and doc.warp_settings()==(thresholds,0x16)
    output=tmp_path/'unsafe.sms'
    doc.save_rom(output)
    assert EditorDocument.open(output).warp_settings()==(thresholds,0x16)
    with pytest.raises(EditError,match='ascending'):
        doc.update_warp_logic((1,3,2,4,5,8,11),0x16)


def test_void_v_is_crisp_purple_with_black_pixel_outline():
    source=Image.new('RGB',(16,16),(20,50,70))
    output=mark_void_tiles(source,((0,0),))
    assert output.getpixel((3,4))==VOID_V_PURPLE
    assert output.getpixel((2,4))==VOID_V_SHADOW
    assert output.getpixel((8,10))==VOID_V_PURPLE
    assert output.getpixel((8,4))==(20,50,70)
    assert output.getpixel((0,8))==VOID_PURPLE
    assert output.getpixel((1,8))==VOID_PURPLE
    assert output.getpixel((2,8))!=VOID_PURPLE


def test_void_pairs_require_exactly_two_isolated_horizontal_metatiles():
    cells=((0,0),(16,0),(48,0),
           (0,16),(16,16),(32,16),
           (128,16),(144,16),
           (240,32),(256,32),
           (80,48),(80,64),
           (64,96),(80,96),(96,112))
    assert valid_void_pairs(cells)==((128,16),(240,32))
    assert valid_void_pairs(())==()


def test_level_void_cells_include_end_and_span_section_boundaries():
    from types import SimpleNamespace as S
    class Model:
        descriptors=[S(guard_start=2)]
        def get_screen(self,desc,section,band):
            meta=[[0]*16 for _ in range(14)]
            if section==0 and band==0:meta[0][15]=0x19
            if section==1 and band==0:meta[0][0]=0x19
            return S(meta=meta)
    model=Model()
    assert level_void_cells(model,0)==((240,0),(256,0))
    assert valid_void_pairs(level_void_cells(model,0))==((240,0),)
    assert level_void_cells(model,0x15)==()


def test_preopened_pairs_require_order_but_not_isolation():
    from types import SimpleNamespace as S
    from pfox.support.void_geometry import level_preopened_void_pairs
    class Model:
        descriptors=[S(guard_start=2)]*29
        def get_screen(self,desc,section,band):
            meta=[[0]*16 for _ in range(14)]
            if band==0 and section==0:
                meta[0][:8]=[0x87,0x88,0x87,0x88,0x88,0x87,0,0x19]
                meta[1][:2]=[0x87,0x88]
                meta[0][15]=0x87
            if band==0 and section==1:
                meta[0][0]=0x88
            return S(meta=meta)
    for level in (0,0x15):
        assert level_preopened_void_pairs(Model(),level)==((0,0),(32,0),(240,0),(0,16))
