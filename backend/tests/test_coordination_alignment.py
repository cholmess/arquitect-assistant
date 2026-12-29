import base64
import io
import json
import math

import fitz
import httpx
import pytest
from PIL import Image
from app.core.coordination_alignment import render_preview, solve_similarity, overlay_previews
from main import app


def fixture_pdf(offset=0):
    with fitz.open() as doc:
        page=doc.new_page(width=400,height=400)
        page.draw_rect(fitz.Rect(70+offset,70,250+offset,250), color=(0,0,0),width=2)
        page.draw_line(fitz.Point(70+offset,70),fitz.Point(250+offset,250),color=(0,0,0),width=2)
        return doc.tobytes()


def test_translation_and_actual_overlay():
    base=render_preview(fixture_pdf(),1)
    moving=render_preview(fixture_pdf(20),1)
    a=[[.175,.175],[.625,.175],[.175,.625]]
    b=[[.225,.175],[.675,.175],[.225,.625]]
    result=overlay_previews(base,moving,a,b,base.fingerprint,moving.fingerprint)
    assert result['status']=='alignment_preview_ready'
    assert result['residual_px']==0
    assert result['scale']==1
    image=Image.open(io.BytesIO(base64.b64decode(result['png_base64'])))
    pixel=image.getpixel((int(image.width*.175),int(image.height*.175)))
    # Coincident line is dark in both channels, not a claimed clash.
    assert max(pixel)<100
    assert 'interferencias físicas' in result['limitations'][1]


def test_similarity_rotation_scale():
    a=[[.2,.2],[.8,.2],[.2,.8]]
    b=[[.3,.7],[.3,.3],[.7,.7]]
    result=solve_similarity((1000,1000),(1000,1000),a,b)
    assert result['status']=='alignment_preview_ready'
    assert math.isclose(result['rotation_deg'],90)
    assert math.isclose(result['scale'],1.5)


def test_independent_anchor_rejects_bad_alignment():
    a=[[.2,.2],[.8,.2],[.2,.8]]
    b=[[.2,.2],[.8,.2],[.4,.8]]
    result=solve_similarity((1000,1000),(1000,1000),a,b)
    assert result['status']=='alignment_rejected'
    assert result['residual_px']>result['tolerance_px']
    assert 'png_base64' not in result
    with pytest.raises(ValueError,match='tercer punto'):
        solve_similarity((1000,1000),(1000,1000),[[.2,.2],[.8,.2],[.4,.2]],b)
    with pytest.raises(ValueError,match='Puntos inválidos'):
        solve_similarity((1000,1000),(1000,1000),[[float('nan'),.2],[.8,.2],[.4,.2]],b)


@pytest.mark.asyncio
async def test_api_previews_and_stale_fingerprint():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        pdf=fixture_pdf()
        res=await client.post('/api/v1/coordination/alignment/preview', data={'page':'1'},files={'file':('a.pdf',pdf,'application/pdf')})
        assert res.status_code==200,res.text
        preview=res.json()
        anchors=[[.2,.2],[.8,.2],[.2,.8]]
        manifest={'base_page':1,'moving_page':1,'base_anchors':anchors,'moving_anchors':anchors,'base_fingerprint':preview['fingerprint'],'moving_fingerprint':'stale'}
        res=await client.post('/api/v1/coordination/alignment/overlay',data={'manifest':json.dumps(manifest)},files={'base':('a.pdf',pdf,'application/pdf'),'moving':('b.pdf',pdf,'application/pdf')})
        assert res.status_code==422
        manifest['moving_fingerprint']=preview['fingerprint']
        res=await client.post('/api/v1/coordination/alignment/overlay',data={'manifest':json.dumps(manifest)},files={'base':('a.pdf',pdf,'application/pdf'),'moving':('b.pdf',pdf,'application/pdf')})
        assert res.status_code==200,res.text
        assert res.json()['status']=='alignment_preview_ready'
