// Reponses d'API figees, capturees sur une instance reelle le 2026-08-06.
// Sans elles la CI audite des pages VIDES : aucune carte, aucun bouton plein,
// donc aucun defaut de contraste visible — c'est exactement l'angle mort qui a
// laissé passer 3.51:1 sur toutes les surfaces rouges pendant des semaines.
// Volontairement reduites a quelques elements par rangee : il faut que la grille
// existe, pas qu'elle soit complete.

export const CONFIG = {
  "version": "Animetix-Champion-v2.4",
  "theme": "auto",
  "language": "fr",
  "maintenance_mode": false,
  "maintenance_message": "",
  "maintenance_until": null,
  "user": {
    "is_authenticated": false,
    "username": null,
    "rank": null
  },
  "features": {
    "EXPERIMENTAL_MODES": true
  }
} as const;

export const EXPLORE = {
  "rows": [
    {
      "kind": "top_rated",
      "title": "Les mieux notés",
      "reason": "Populaire en ce moment",
      "seed": null,
      "items": [
        {
          "id": "52991",
          "title": "Sousou no Frieren",
          "title_native": "葬送のフリーレン",
          "title_english": "Frieren: Beyond Journey’s End",
          "media_type": "Anime",
          "image": "https://s4.anilist.co/file/anilistcdn/media/anime/cover/medium/bx154587-qQTzQnEJJ3oB.jpg",
          "synopsis_fr": null,
          "year": 2023,
          "popularity": 456965,
          "rating": 91.0,
          "genres": [
            "Adventure",
            "Drama",
            "Fantasy"
          ],
          "studios": [
            "MADHOUSE"
          ]
        },
        {
          "id": "5114",
          "title": "Hagane no Renkinjutsushi: FULLMETAL ALCHEMIST",
          "title_native": "鋼の錬金術師 FULLMETAL ALCHEMIST",
          "title_english": "Fullmetal Alchemist: Brotherhood",
          "media_type": "Anime",
          "image": "https://s4.anilist.co/file/anilistcdn/media/anime/cover/medium/bx5114-nSWCgQlmOMtj.jpg",
          "synopsis_fr": null,
          "year": 2009,
          "popularity": 710505,
          "rating": 90.0,
          "genres": [
            "Action",
            "Adventure",
            "Drama",
            "Fantasy"
          ],
          "studios": [
            "bones"
          ]
        },
        {
          "id": "11061",
          "title": "HUNTER×HUNTER (2011)",
          "title_native": "HUNTER×HUNTER (2011)",
          "title_english": "Hunter x Hunter (2011)",
          "media_type": "Anime",
          "image": "https://s4.anilist.co/file/anilistcdn/media/anime/cover/medium/bx11061-y5gsT1hoHuHw.png",
          "synopsis_fr": "Nouvelle adaptation du manga éponyme de Yoshihiro Togashi.\n\nUn Hunter est un aventurier d’élite qui parcourt le monde pour accomplir les missions les plus périlleuses, qu'il s'agisse de traquer de redoutables criminels ou d'explorer les confins de terres inconnues à la recherche de trésors perdus. Gon est un jeune garçon dont le père, lui-même Hunter, a disparu il y a bien longtemps. Persuadé qu'en suivant les traces de son géniteur, il parviendra un jour à le retrouver, Gon décide, dès ses douze ans, de quitter son foyer. Il se lance alors le défi de passer l'examen de Hunter, une épreuve sélective réputée pour son taux de réussite dérisoire et sa dangerosité mortelle.\n\nDurant l'examen, il se lie d'amitié avec Kurapika, un survivant consumé par un désir de vengeance, Leorio, un aspirant médecin, et Killua, un jeune ex-assassin rebelle. Ensemble, leur amitié indéfectible sera leur plus grand rempart face aux innombrables épreuves et menaces mortelles qui jalonnent la dangereuse carrière de Hunter.",
          "year": 2011,
          "popularity": 820181,
          "rating": 89.0,
          "genres": [
            "Action",
            "Adventure",
            "Fantasy"
          ],
          "studios": [
            "MADHOUSE",
            "Studio Live"
          ]
        }
      ]
    },
    {
      "kind": "new",
      "title": "Nouveautés",
      "reason": "Ajouts récents",
      "seed": null,
      "items": [
        {
          "id": "56009",
          "title": "Yuusha Kei ni Shosu: Choubatsu Yuusha 9004-tai Keimu Kiroku",
          "title_native": "勇者刑に処す 懲罰勇者9004隊刑務記録",
          "title_english": "Sentenced to Be a Hero",
          "media_type": "Anime",
          "image": "https://s4.anilist.co/file/anilistcdn/media/anime/cover/medium/bx167152-O1pm6DWwifBD.jpg",
          "synopsis_fr": null,
          "year": 2026,
          "popularity": 151305,
          "rating": 81.0,
          "genres": [
            "Action",
            "Drama",
            "Fantasy"
          ],
          "studios": [
            "Studio KAI"
          ]
        },
        {
          "id": "62001",
          "title": "Yomi no Tsugai",
          "title_native": "黄泉のツガイ",
          "title_english": "Daemons of the Shadow Realm",
          "media_type": "Anime",
          "image": "https://s4.anilist.co/file/anilistcdn/media/anime/cover/medium/bx195600-moI0UFArtOme.jpg",
          "synopsis_fr": null,
          "year": 2026,
          "popularity": 116949,
          "rating": 78.0,
          "genres": [
            "Action",
            "Adventure",
            "Comedy",
            "Fantasy",
            "Supernatural"
          ],
          "studios": [
            "bones film",
            "bones"
          ]
        },
        {
          "id": "60371",
          "title": "Seihantai na Kimi to Boku",
          "title_native": "正反対な君と僕",
          "title_english": "You and I Are Polar Opposites",
          "media_type": "Anime",
          "image": "https://s4.anilist.co/file/anilistcdn/media/anime/cover/medium/bx184951-s8Lg2muPBhdX.jpg",
          "synopsis_fr": null,
          "year": 2026,
          "popularity": 107114,
          "rating": 83.0,
          "genres": [
            "Comedy",
            "Romance",
            "Slice of Life"
          ],
          "studios": []
        }
      ]
    }
  ],
  "personalized": false
} as const;

export const LEADERBOARD = [
  {
    "position": 1,
    "username": "qwtest2",
    "points": 0,
    "xp": 0,
    "level": 1,
    "avatar": null,
    "is_me": false
  },
  {
    "position": 2,
    "username": "temp_test_user",
    "points": 0,
    "xp": 0,
    "level": 1,
    "avatar": null,
    "is_me": false
  },
  {
    "position": 3,
    "username": "missaw.redfox",
    "points": 0,
    "xp": 250,
    "level": 1,
    "avatar": null,
    "is_me": false
  }
] as const;

export const WORLD_BOSS = {
  "id": 2,
  "title": "RAID OMEGA · S31",
  "media_type": "Anime",
  "total_hp": 100000,
  "current_hp": 100000,
  "community_hints": [],
  "is_active": true,
  "start_date": "2026-08-01T23:18:53.222525Z",
  "end_date": "2026-08-08T23:18:53.047668Z",
  "reward_xp": 1000,
  "current_phase": 1,
  "phase_modifiers": {}
} as const;
