# Instructions pour les agents

- Langue : répondre et rédiger en français.
- Ordre des travaux : [ROADMAP.md](ROADMAP.md) uniquement. Procédures des lots R16 :
  [docs/HANDOFF_CODEX_R16_2026-10-16.md](docs/HANDOFF_CODEX_R16_2026-10-16.md).
- Protocole scientifique : [.grok/skills/upscale-lab-protocol/SKILL.md](.grok/skills/upscale-lab-protocol/SKILL.md).
- Interdits : aucune dépense ni commande, aucune GitHub Action ou CI hébergée, aucun
  usage de la messagerie ou des réseaux sociaux du propriétaire, aucun `git push`
  sans accord, aucun `git reset`/`clean`/`stash` global.
- Ne pas éditer à la main le bloc généré de `STATUS.md`
  (`python scripts/generate_roadmap_state.py`).

## Contrôles

```bash
npm --prefix app run check
cargo test --manifest-path app/src-tauri/Cargo.toml
.venv/bin/python -m pytest -q tests/<fichier>
bash scripts/check-local.sh   # gate complet, environ 25 minutes
```

Ne jamais relever un seuil ni ajouter un skip pour faire passer un contrôle.
