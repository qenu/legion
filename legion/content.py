"""Game content as pure data -- THE patch.

Identity is the stable `key` (snake_case, never changes); `name` is display
text and patches freely (rename/localize at will). All cross-references use
keys. Lifecycle: add `"_status": "disable"` to pull something from gameplay
without touching player data, `"remove"` to tombstone explicitly -- and any
key that simply DISAPPEARS from this file is tombstoned automatically at
apply (rows are never hard-deleted; the /patch review shows removals).
"""

PATCH: dict = {
    "version": "0.5.0",
    "notes": "Weekly legion boss: from legion Lv5, /expedition opens the Ancient Golem, one shared HP pool per legion per week. Two runs a day each; three or more runs earn the kill reward of magic shards.",
    "materials": [
        {
            "key": "magic_shard",
            "name": "魔晶碎片",
            "rarity": 2,
            "description": "蘊含魔力的結晶碎片，可用來強化武器。",
        },
        {
            "key": "iron_ore",
            "name": "鐵礦石",
            "rarity": 1,
            "description": "帶著鏽色紋路的礦石，鍛造的基礎。",
        },
        {
            "key": "rough_stone",
            "name": "粗礦石",
            "rarity": 1,
            "description": "未經雕琢的石塊，堆起來就是牆。",
        },
        {
            "key": "sunherb",
            "name": "日光草",
            "rarity": 1,
            "description": "向著太陽生長的藥草，氣味清香。",
        },
        {
            "key": "duskberry",
            "name": "野莓果",
            "rarity": 1,
            "description": "黃昏時分採摘最甜，小心別吃太多。",
        },
        {
            "key": "boar_hide",
            "name": "野豬皮",
            "rarity": 2,
            "description": "厚實耐磨，是護具與握柄的好材料。",
        },
        {
            "key": "slime_goo",
            "name": "史萊姆黏液",
            "rarity": 1,
            "description": "黏糊糊的，據說軍團的倉庫牆縫全靠它。",
        },
        {
            "key": "wolf_fang",
            "name": "狼牙",
            "rarity": 2,
            "description": "鋒利依舊，彷彿還帶著低沉的咆哮。",
        },
        {
            "key": "wolf_hide",
            "name": "狼皮",
            "rarity": 2,
            "description": "厚實耐磨，是護具與握柄的好材料。",
        },
        {
            "key": "golem_core",
            "name": "魔像核心",
            "rarity": 3,
            "description": "仍在微微發燙的核心，蘊含古老的力量。",
        },
        {
            "key": "hearty_stew",
            "name": "燉菜",
            "kind": "food",
            "rarity": 1,
            "stat_bonus_type": "regen",
            "stat_bonus_value": 2,
            "duration": 30,
            "description": "熱騰騰的一鍋，喝下去暖到骨子裡。",
        },
        {
            "key": "bitter_tonic",
            "name": "苦藥水",
            "kind": "potion",
            "rarity": 2,
            "stat_bonus_type": "hp",
            "stat_bonus_value": 40,
            "description": "苦到皺眉，但能把人從鬼門關拉回來。",
        },
        {
            "key": "healing_potion",
            "name": "治癒藥水",
            "kind": "potion",
            "rarity": 1,
            "stat_bonus_type": "hp",
            "stat_bonus_value": 15,
            "description": "小小一瓶，能快速回復少量生命。",
        },
        {
            "key": "rabbit_foot",
            "name": "兔腳",
            "rarity": 2,
            "description": "傳說中能帶來好運的兔腳，摸起來軟軟的。",
        },
        {
            "key": "lizard_tail",
            "name": "蜥蜴尾巴",
            "rarity": 2,
            "description": "斷掉的尾巴仍在微微蠕動，彷彿還能咬人。",
        },
        {
            "key": "molt_skin",
            "name": "脫落的皮",
            "rarity": 2,
            "description": "脫落的皮，感覺有點噁心。",
        },
        {
            "key": "spring_roll",
            "name": "春捲",
            "kind": "food",
            "rarity": 2,
            "stat_bonus_type": "speed",
            "stat_bonus_value": 3,
            "duration": 30,
            "description": "半透明的外皮，裡面包著各種蔬菜，吃起來清爽。",
        },
        {
            "key": "flame_lizard_core",
            "name": "火蜥蜴核心",
            "rarity": 3,
            "description": "仍在微微發燙的核心，蘊含古老的火焰力量。",
        },
        {
            "key": "dark_golem_core",
            "name": "黑石魔像核心",
            "rarity": 3,
            "description": "仍在微微發燙的核心，蘊含古老的黑暗力量。",
        },
        {
            "key": "cobweb",
            "name": "蜘蛛網",
            "rarity": 1,
            "description": "蜘蛛吐出的絲，黏黏的，能用來製作一些東西。",
        },
        {
            "key": "spider_fang",
            "name": "蜘蛛牙",
            "rarity": 2,
            "description": "鋒利的蜘蛛牙，帶有微弱的毒性。",
        },
        {
            "key": "rabbit_porridge",
            "name": "兔肉粥",
            "kind": "food",
            "rarity": 2,
            "stat_bonus_type": "regen",
            "stat_bonus_value": 5,
            "duration": 30,
            "description": "神秘的兔肉粥，非常的黏稠美味。",
        },
        {
            "key": "thick_bark",
            "name": "厚樹皮",
            "rarity": 2,
            "description": "堅硬的樹皮，可以用來製作防具。",
        },
        {
            "key": "raspberry",
            "name": "樹莓",
            "rarity": 2,
            "description": "酸甜的樹莓，吃起來非常爽口。",
        },
        {
            "key": "red_potion",
            "name": "紅色藥水",
            "kind": "potion",
            "rarity": 2,
            "stat_bonus_type": "hp",
            "stat_bonus_value": 60,
            "description": "紅色的藥水，能快速回復生命。",
        },
        {
            "key": "poison_gland",
            "name": "毒腺",
            "rarity": 3,
            "description": "分泌毒液的腺體，能用來製作。",
        },
        {
            "key": "silver_ore",
            "name": "銀礦石",
            "rarity": 3,
            "description": "閃閃發光的銀礦石，可以用來製作武器和裝備。",
        },
        {
            "key": "moss_patch",
            "name": "苔蘚",
            "rarity": 1,
            "description": "柔軟的苔蘚，可以用來製作一些東西。",
        },
        {
            "key": "green_potion",
            "name": "綠色藥水",
            "kind": "potion",
            "rarity": 2,
            "stat_bonus_type": "poison_res",
            "stat_bonus_value": 4,
            "duration": 30,
            "description": "綠色的藥水，喝下後能抵抗一些毒素。",
        },
        {
            "key": "ancient_golem_core",
            "name": "古代魔像核心",
            "rarity": 4,
            "description": "古代魔像的核心，蘊含強大的力量。",
        },
        {
            "key": "spider_silk",
            "name": "蜘蛛絲",
            "rarity": 3,
            "description": "蜘蛛吐出的絲，黏黏的，能用來製作一些東西。",
        },
        {
            "key": "spider_egg",
            "name": "蜘蛛卵",
            "rarity": 4,
            "description": "蜘蛛的卵，裡面似乎有小蜘蛛。",
        },
        {
            "key": "spider_scythe",
            "name": "蜘蛛巨鐮",
            "rarity": 5,
            "description": "恐懼蜘蛛的鐮，鋒利無比，能用來製作武器。",
        },
        {
            "key": "spider_eye",
            "name": "蜘蛛眼球",
            "rarity": 3,
            "description": "蜘蛛的眼球，能用來製作一些東西。",
        },
        {
            "key": "tail_soup",
            "name": "尾骨湯",
            "kind": "food",
            "rarity": 2,
            "stat_bonus_type": "def",
            "stat_bonus_value": 5,
            "duration": 30,
            "description": "用尾骨熬製的湯，滋味獨特。",
        },
        {
            "key": "ice_golem_core",
            "name": "冰霜魔像核心",
            "rarity": 4,
            "description": "寒氣逼人的核心，觸碰時指尖會結霜。",
        },
        {
            "key": "rock_golem_core",
            "name": "岩石魔像核心",
            "rarity": 4,
            "description": "沉重無比的核心，堅硬得難以留下刮痕。",
        },
        {
            "key": "enchanted_golem_core",
            "name": "附魔魔像核心",
            "rarity": 4,
            "description": "刻滿符文的核心，隱隱流動著魔力。",
        },
        {
            "key": "lava_golem_core",
            "name": "熔岩魔像核心",
            "rarity": 4,
            "description": "內部仍有熔岩翻湧的核心，熱得燙手。",
        },
        {
            "key": "frost_essence",
            "name": "冰霜精華",
            "rarity": 3,
            "description": "凝結成晶的寒氣，永遠不會融化。",
        },
        {
            "key": "magic_essence",
            "name": "魔法精華",
            "rarity": 3,
            "description": "純粹的魔力結晶，在黑暗中微微發光。",
        },
        {
            "key": "fire_essence",
            "name": "火焰精華",
            "rarity": 3,
            "description": "封存在結晶中的火焰，仍在靜靜燃燒。",
        },
        {
            "key": "rock_salt",
            "name": "岩鹽",
            "rarity": 2,
            "description": "礦坑裡敲下來的鹽塊，烹飪用得上。",
        },
        {
            "key": "sulfur",
            "name": "硫磺",
            "rarity": 2,
            "description": "黃色的礦物，味道有點刺鼻。",
        },
        {
            "key": "meteoric_iron",
            "name": "隕鐵",
            "rarity": 4,
            "description": "從天上掉下來的鐵塊，非常少見。",
        },
        {
            "key": "mint",
            "name": "薄荷",
            "rarity": 2,
            "description": "聞起來很清涼的葉子。",
        },
        {
            "key": "night_flower",
            "name": "夜花",
            "rarity": 3,
            "description": "只在晚上開的花。",
        },
        {
            "key": "bay_leaf",
            "name": "香葉",
            "rarity": 4,
            "description": "香氣濃郁的葉子，燉煮時放一片就夠了。",
        },
        {
            "key": "garden_salad",
            "name": "野菜沙拉",
            "kind": "food",
            "rarity": 1,
            "stat_bonus_type": "speed",
            "stat_bonus_value": 1,
            "duration": 30,
            "description": "剛摘的野菜，拌一拌就能吃。",
        },
        {
            "key": "roast_rabbit",
            "name": "烤兔腿",
            "kind": "food",
            "rarity": 2,
            "stat_bonus_type": "atk",
            "stat_bonus_value": 4,
            "duration": 30,
            "description": "撒了鹽的烤兔腿，外皮很脆。",
        },
        {
            "key": "raspberry_pie",
            "name": "樹莓派",
            "kind": "food",
            "rarity": 2,
            "stat_bonus_type": "taunt",
            "stat_bonus_value": 10,
            "duration": 30,
            "description": "香味飄得很遠，容易引來注意。",
        },
        {
            "key": "mint_spring_roll",
            "name": "薄荷春捲",
            "kind": "food",
            "rarity": 3,
            "stat_bonus_type": "speed",
            "stat_bonus_value": 6,
            "duration": 30,
            "description": "加了薄荷的春捲，吃完很有精神。",
        },
        {
            "key": "herb_risotto",
            "name": "香草燉飯",
            "kind": "food",
            "rarity": 4,
            "stat_bonus_type": "atk",
            "stat_bonus_value": 8,
            "duration": 60,
            "description": "用尾骨湯慢慢煮的燉飯，很有飽足感。",
        },
        {
            "key": "mint_potion",
            "name": "薄荷藥水",
            "kind": "potion",
            "rarity": 3,
            "stat_bonus_type": "hp",
            "stat_bonus_value": 90,
            "description": "清涼的藥水，能回復不少生命。",
        },
        {
            "key": "fireproof_potion",
            "name": "抗火藥水",
            "kind": "potion",
            "rarity": 3,
            "stat_bonus_type": "fire_res",
            "stat_bonus_value": 10,
            "duration": 30,
            "description": "喝起來有硫磺味，能抵擋火焰。",
        },
        {
            "key": "antitoxin_potion",
            "name": "抗毒藥水",
            "kind": "potion",
            "rarity": 3,
            "stat_bonus_type": "poison_res",
            "stat_bonus_value": 8,
            "duration": 30,
            "description": "比綠色藥水更能抵抗毒素。",
        },
        {
            "key": "special_tonic",
            "name": "特效藥",
            "kind": "potion",
            "rarity": 4,
            "stat_bonus_type": "hp",
            "stat_bonus_value": 9999,
            "description": "能讓人完全恢復，陣亡時也能使用。",
        },
        {
            "key": "old_bone",
            "name": "枯骨",
            "rarity": 3,
            "description": "墓地裡隨處可見的骨頭，乾燥而堅硬。",
        },
        {
            "key": "burial_cloth",
            "name": "裹屍布",
            "rarity": 3,
            "description": "包裹亡者的舊布，帶著一絲寒意。",
        },
    ],
    "categories": [
        {
            "key": "sword",
            "name": "刀劍",
            "bonus_stat": [
                {"level": 3, "stat_bonus_type": "speed", "value": 3},
                {"level": 6, "stat_bonus_type": "atk", "value": 5},
            ],
        },
        {
            "key": "bow",
            "name": "弓箭",
            "bonus_stat": [
                {"level": 3, "stat_bonus_type": "atk", "value": 2},
                {"level": 6, "stat_bonus_type": "speed", "value": 4},
            ],
        },
        {
            "key": "staff",
            "name": "法器",
            "bonus_stat": [
                {"level": 3, "stat_bonus_type": "hp", "value": 15},
                {"level": 6, "stat_bonus_type": "atk", "value": 4},
            ],
        },
        {
            "key": "shield",
            "name": "盾牌",
            "bonus_stat": [
                {"level": 3, "stat_bonus_type": "def", "value": 5},
                {"level": 6, "stat_bonus_type": "taunt", "value": 5},
            ],
        },
    ],
    # ------------------------------------------------------------------
    # ACTIVE SKILLS -- every viable field:
    #   key          (required) stable snake_case identity; never rename
    #   name         (required) display text, patches freely
    #   description  optional flavor text
    #   effect_type  (required) one of:
    #     damage       -- hits the target (def applies)
    #     fire_damage  -- damage, first reduced by the target's fire_res
    #     cold_damage  -- damage, first reduced by the target's cold_res
    #                     (negative res = weakness = extra damage; def
    #                      applies after the resistance)
    #     heal    -- restores the lowest-HP-ratio ALLY
    #     shield  -- self-shield, absorbs all damage before HP; re-cast
    #                refreshes (max), never stacks
    #     stun    -- target loses effect_value ROUNDS of turns
    #     bleed   -- DoT: effect_value per round for 3 rounds
    #     poison  -- DoT: base + 1% of victim's max HP per round
    #     burn    -- DoT: base, 30% chance per round to deal double
    #     freeze  -- DoT: base, and 30% chance to skip each turn (3 turns)
    #   effect_value (required) number or formula string, resolved at USE
    #                time against live stats:
    #     legacy vars:  {atk} {def} {speed} {hp} {max_hp}
    #     namespaced:   {player.attack} {player.defense} {player.speed}
    #                   {player.health} {player.max_health}
    #                   {player.missing_health} {player.taunt} {player.shield}
    #                   {target.*}  (same attrs; target = the ENEMY hit)
    #     percent:      "{player.attack}*20% + 5"  (N% -> N/100)
    #   cooldown     the wielder's OWN turns between uses (0 = every turn);
    #                also the warm-up before the FIRST use
    #   _status      optional: "disable" pulls it from combat, "remove"
    #                tombstones (absence from this file also tombstones)
    # ------------------------------------------------------------------
    "active_skills": [
        {
            "key": "slash",
            "name": "斬擊",
            "effect_type": "damage",
            "effect_value": "{player.attack} + 6",
            "cooldown": 1,
        },
        {
            "key": "cleave",
            "name": "劈砍",
            "effect_type": "damage",
            "effect_value": "{player.attack} + 12",
            "cooldown": 3,
        },
        {
            "key": "piercing_shot",
            "name": "穿刺射擊",
            "effect_type": "damage",
            "effect_value": "{player.attack} + 12",
            "cooldown": 1,
        },
        {
            "key": "barbed_arrow",
            "name": "帶刺箭",
            "effect_type": "bleed",
            "effect_value": "{player.attack} * 30%",
            "cooldown": 3,
        },
        {
            "key": "spark",
            "name": "火花",
            "effect_type": "damage",
            "effect_value": "{player.attack} + 6",
            "cooldown": 1,
        },
        {
            "key": "mend",
            "name": "治癒",
            "effect_type": "heal",
            "effect_value": "{player.attack} + 5",
            "cooldown": 3,
        },
        {
            "key": "dazing_blow",
            "name": "眩暈打擊",
            "effect_type": "stun",
            "effect_value": 1,
            "cooldown": 3,
        },
        {
            "key": "smash",
            "name": "粉碎",
            "effect_type": "damage",
            "effect_value": "{player.attack} + 8",
            "cooldown": 2,
        },
        {
            "key": "rending_howl",
            "name": "撕裂咆哮",
            "effect_type": "bleed",
            "effect_value": "{player.attack} * 30%",
            "cooldown": 3,
        },
        {
            "key": "quake",
            "name": "震攝",
            "effect_type": "damage",
            "effect_value": "{player.attack} + 15",
            "cooldown": 3,
        },
        {
            "key": "rock_throw",
            "name": "投擲碎石",
            "effect_type": "damage",
            "effect_value": "{player.attack} + 10",
            "cooldown": 2,
        },
        {
            "key": "flame_throw",
            "name": "火焰噴射",
            "effect_type": "fire_damage",
            "effect_value": "{player.attack} + 20",
            "cooldown": 3,
        },
        {
            "key": "poison_fang",
            "name": "毒牙",
            "effect_type": "poison",
            "effect_value": "{player.attack} * 20%",
            "cooldown": 3,
        },
        {
            "key": "focus_shot",
            "name": "專注射擊",
            "effect_type": "damage",
            "effect_value": "{player.attack} + 15",
            "cooldown": 1,
        },
        {
            "key": "flame_arrow",
            "name": "火焰箭",
            "effect_type": "burn",
            "effect_value": "{player.attack} * 20%",
            "cooldown": 3,
        },
        {
            "key": "fire_slash",
            "name": "火焰斬擊",
            "effect_type": "burn",
            "effect_value": "{player.attack} * 50%",
            "cooldown": 1,
        },
        {
            "key": "poison_arrow",
            "name": "毒箭",
            "effect_type": "poison",
            "effect_value": "{player.attack} * 20%",
            "cooldown": 3,
        },
        {
            "key": "perserverance",
            "name": "堅毅",
            "effect_type": "shield",
            "effect_value": "{player.max_health} * 10%",
            "cooldown": 3,
        },
        {
            "key": "poison_bite",
            "name": "毒咬",
            "effect_type": "poison",
            "effect_value": "{player.attack} * 20%",
            "cooldown": 2,
        },
        {
            "key": "poison_throw",
            "name": "毒液投擲",
            "effect_type": "poison",
            "effect_value": "{target.max_health} * 3%",
            "cooldown": 3,
        },
        {
            "key": "quick_strike",
            "name": "快速打擊",
            "effect_type": "damage",
            "effect_value": "{player.attack} + 20",
            "cooldown": 1,
        },
        {
            "key": "death_blow",
            "name": "致命一擊",
            "effect_type": "damage",
            "effect_value": "{player.attack} * 2 + 10",
            "cooldown": 3,
        },
        {
            "key": "ice_blast",
            "name": "冰霜衝擊",
            "effect_type": "cold_damage",
            "effect_value": "{player.attack} + 15",
            "cooldown": 3,
        },
        {
            "key": "lava_blast",
            "name": "熔岩衝擊",
            "effect_type": "fire_damage",
            "effect_value": "{player.attack} + 15",
            "cooldown": 3,
        },
        {
            "key": "grave_chill",
            "name": "墓寒",
            "effect_type": "freeze",
            "effect_value": "{player.attack} * 20%",
            "cooldown": 3,
        },
    ],
    # stat_bonus_type: hp, atk, def, speed, taunt
    # ------------------------------------------------------------------
    # PASSIVE SKILLS -- every viable field:
    #   key              (required) stable snake_case identity; never rename
    #   name             (required) display text, patches freely
    #   description      optional flavor text
    #   stat_bonus_type  (required) one of:
    #     hp / atk / def / speed  -- flat combat-stat bonus
    #     taunt   -- aggro pull (mob targeting weight; not a combat stat)
    #     regen   -- HP per minute, out-of-combat only
    #     bleed_res / poison_res / fire_res / cold_res
    #             -- flat reduction, floor 0, on the whole ELEMENT:
    #                bleed_res/poison_res hit every proc of that DoT
    #                (tick and bonus alike); fire_res also reduces
    #                fire_damage hits and burn DoTs; cold_res likewise
    #                covers cold_damage and freeze DoTs (the freeze
    #                turn-skip stays). NEGATIVE values are WEAKNESSES:
    #                fire_res "-5" = every fire hit / burn proc lands 5
    #                harder -- the elemental counter-pick lever for mobs.
    #   stat_bonus_value (required) number or formula string, evaluated
    #                against BASE stats (before any passive applies) --
    #                {player.*} allowed, {target.*} is NOT (no target;
    #                the patch validator rejects it)
    #   _status          optional: "disable" / "remove" (see actives)
    # On weapons these scale with mount tier and craft mutation; on mobs
    # they apply raw and may be gated by requirement_type
    # (hp_below / player_dead / round).
    # ------------------------------------------------------------------
    "passive_skills": [
        {
            "key": "grit",
            "name": "堅毅",
            "stat_bonus_type": "hp",
            "stat_bonus_value": 20,
        },
        {
            "key": "fleetfoot",
            "name": "迅捷",
            "stat_bonus_type": "speed",
            "stat_bonus_value": 3,
        },
        {
            "key": "focus",
            "name": "專注",
            "stat_bonus_type": "atk",
            "stat_bonus_value": 5,
        },
        {
            "key": "thick_hide",
            "name": "堅硬",
            "stat_bonus_type": "def",
            "stat_bonus_value": 4,
        },
        {
            "key": "enrage",
            "name": "狂怒",
            "stat_bonus_type": "atk",
            "stat_bonus_value": 15,
        },
        {
            "key": "haste",
            "name": "加速",
            "stat_bonus_type": "speed",
            "stat_bonus_value": 5,
        },
        {
            "key": "provoke",
            "name": "挑釁",
            "stat_bonus_type": "taunt",
            "stat_bonus_value": 6,
        },
        {
            "key": "exoskeletal",
            "name": "外骨骼",
            "stat_bonus_type": "def",
            "stat_bonus_value": 8,
        },
        {
            "key": "resilience",
            "name": "韌性",
            "stat_bonus_type": "hp",
            "stat_bonus_value": 40,
        },
        {
            "key": "sharpness",
            "name": "鋒利",
            "stat_bonus_type": "atk",
            "stat_bonus_value": 10,
        },
        {
            "key": "vitality",
            "name": "活力",
            "stat_bonus_type": "regen",
            "stat_bonus_value": 3,
        },
        {
            "key": "consumption",
            "name": "進食",
            "stat_bonus_type": "regen",
            "stat_bonus_value": 2,
        },
        {
            "key": "poison_mastery",
            "name": "毒素精通",
            "stat_bonus_type": "poison_res",
            "stat_bonus_value": 5,
        },
        {
            "key": "flame_weakness",
            "name": "火焰弱點",
            "stat_bonus_type": "fire_res",
            "stat_bonus_value": -5
        },
        {
            "key": "ice_mastery",
            "name": "冰霜精通",
            "stat_bonus_type": "cold_res",
            "stat_bonus_value": 5,
        },
        {
            "key": "magic_mastery",
            "name": "魔法精通",
            "stat_bonus_type": "fire_res",
            "stat_bonus_value": 5,
        },
        {
            "key": "undead_body",
            "name": "亡者之軀",
            "stat_bonus_type": "poison_res",
            "stat_bonus_value": 8,
        },
    ],
    "weapons": [
        {
            "key": "rusty_sword",
            "name": "生鏽長劍",
            "category": "sword",
            "actives": [{"skill": "slash", "tier": 1, "req": 0}],
            "passives": [{"skill": "grit", "tier": 1, "req": 0}],
        },
        {
            "key": "vine_bow",
            "name": "藤蔓弓",
            "category": "bow",
            "actives": [
                {"skill": "piercing_shot", "tier": 1, "req": 0},
                {"skill": "barbed_arrow", "tier": 2, "req": 2},
            ],
            "passives": [{"skill": "fleetfoot", "tier": 1, "req": 0}],
        },
        {
            "key": "old_staff",
            "name": "老舊法杖",
            "category": "staff",
            "actives": [
                {"skill": "spark", "tier": 1, "req": 0},
                {"skill": "mend", "tier": 1, "req": 1},
            ],
            "passives": [],
        },
        {
            "key": "iron_sword",
            "name": "鐵劍",
            "category": "sword",
            "actives": [
                {"skill": "slash", "tier": 2, "req": 0},
                {"skill": "cleave", "tier": 2, "req": 2},
                {"skill": "dazing_blow", "tier": 1, "req": 4},
            ],
            "passives": [
                {"skill": "grit", "tier": 1, "req": 0},
                {"skill": "focus", "tier": 2, "req": 3},
            ],
        },
        {
            "key": "fang_dagger",
            "name": "狼牙短刀",
            "category": "sword",
            "actives": [{"skill": "slash", "tier": 1, "req": 1}],
            "passives": [{"skill": "fleetfoot", "tier": 1, "req": 2}],
            "main_weapon": False,  # sub-hand; shares sword mastery
        },
        {
            "key": "golem_staff",
            "name": "魔像法杖",
            "category": "staff",
            "actives": [
                {"skill": "rock_throw", "tier": 2, "req": 3},
                {"skill": "mend", "tier": 2, "req": 3},
                {"skill": "quake", "tier": 2, "req": 4},
            ],
            "passives": [
                {"skill": "focus", "tier": 2, "req": 3},
            ],
        },
        {
            "key": "hunter_bow",
            "name": "獵弓",
            "category": "bow",
            "actives": [
                {"skill": "piercing_shot", "tier": 3, "req": 2},
                {"skill": "barbed_arrow", "tier": 3, "req": 3},
            ],
            "passives": [
                {"skill": "fleetfoot", "tier": 2, "req": 2},
                {"skill": "focus", "tier": 2, "req": 2},
            ],
        },
        {
            "key": "stone_shield",
            "name": "石盾",
            "category": "shield",
            "actives": [{"skill": "quake", "tier": 1, "req": 4}],
            "passives": [
                {"skill": "thick_hide", "tier": 2, "req": 1},
                {"skill": "grit", "tier": 3, "req": 0},
            ],
            "main_weapon": False,
        },
        {
            "key": "blessed_gloves",
            "name": "祝福手套",
            "category": "staff",
            "actives": [{"skill": "mend", "tier": 1, "req": 2}],
            "passives": [{"skill": "focus", "tier": 1, "req": 2}],
            "main_weapon": False,
        },
        {
            "key": "flame_lizard_staff",
            "name": "火蜥蜴法杖",
            "category": "staff",
            "actives": [
                {"skill": "spark", "tier": 3, "req": 2},
                {"skill": "flame_throw", "tier": 2, "req": 4},
            ],
            "passives": [{"skill": "focus", "tier": 2, "req": 3}],
        },
        {
            "key": "dark_stone_sword",
            "name": "黑石巨劍",
            "category": "sword",
            "actives": [
                {"skill": "slash", "tier": 3, "req": 2},
                {"skill": "cleave", "tier": 3, "req": 4},
                {"skill": "smash", "tier": 2, "req": 5},
            ],
            "passives": [
                {"skill": "grit", "tier": 2, "req": 3},
                {"skill": "focus", "tier": 2, "req": 3},
                {"skill": "enrage", "tier": 1, "req": 5},
            ],
        },
        {
            "key": "sleeve_arrow",
            "name": "袖箭",
            "category": "bow",
            "actives": [{"skill": "barbed_arrow", "tier": 2, "req": 2}],
            "passives": [],
            "main_weapon": False,
        },
        {
            "key": "flame_lizard_bow",
            "name": "火蜥弓",
            "category": "bow",
            "actives": [
                {"skill": "focus_shot", "tier": 2, "req": 2},
                {"skill": "flame_arrow", "tier": 2, "req": 3},
            ],
            "passives": [
                {"skill": "fleetfoot", "tier": 2, "req": 2},
                {"skill": "focus", "tier": 2, "req": 3},
                {"skill": "haste", "tier": 1, "req": 4},
            ],
        },
        {
            "key": "forged_shield",
            "name": "鍛造盾牌",
            "category": "shield",
            "actives": [],
            "passives": [
                {"skill": "thick_hide", "tier": 2, "req": 2},
                {"skill": "grit", "tier": 2, "req": 3},
                {"skill": "provoke", "tier": 1, "req": 4},
                {"skill": "vitality", "tier": 1, "req": 3},
            ],
            "main_weapon": False,
        },
        {
            "key": "burning_blade",
            "name": "燃燒之刃",
            "category": "sword",
            "actives": [
                {"skill": "fire_slash", "tier": 1, "req": 5},
                {"skill": "cleave", "tier": 3, "req": 2},
            ],
            "passives": [
                {"skill": "grit", "tier": 2, "req": 4},
                {"skill": "focus", "tier": 2, "req": 4},
                {"skill": "enrage", "tier": 2, "req": 6},
            ],
        },
        {
            "key": "spider_fang_blade",
            "name": "蜘蛛牙",
            "category": "sword",
            "actives": [
                {"skill": "poison_bite", "tier": 4, "req": 5},
                {"skill": "slash", "tier": 3, "req": 2},
                {"skill": "cleave", "tier": 3, "req": 4},
            ],
            "passives": [
                {"skill": "grit", "tier": 2, "req": 4},
                {"skill": "focus", "tier": 2, "req": 4},
                {"skill": "enrage", "tier": 1, "req": 5},
                {"skill": "haste", "tier": 3, "req": 7},
            ],
        },
        {
            "key": "spider_web_bow",
            "name": "蛛網弓",
            "category": "bow",
            "actives": [
                {"skill": "piercing_shot", "tier": 2, "req": 2},
                {"skill": "poison_arrow", "tier": 2, "req": 5},
            ],
            "passives": [
                {"skill": "fleetfoot", "tier": 2, "req": 4},
                {"skill": "focus", "tier": 2, "req": 4},
                {"skill": "haste", "tier": 1, "req": 5},
            ],
        },
        {"key": "dark_golem_shield",
         "name": "黑石像盾",
            "category": "shield",
            "actives": [
                {"skill": "quake", "tier": 1, "req": 2},
                {"skill": "perserverance", "tier": 2, "req": 4}
            ],
            "passives": [
                {"skill": "provoke", "tier": 3, "req": 2},
                {"skill": "grit", "tier": 3, "req": 5},
                {"skill": "exoskeletal", "tier": 2, "req": 6},
                {"skill": "resilience", "tier": 3, "req": 4}
            ],
        },
        {
            "key": "ancient_golem_staff",
            "name": "古代魔像法杖",
            "category": "staff",
            "actives": [
                {"skill": "rock_throw", "tier": 3, "req": 4},
                {"skill": "quake", "tier": 3, "req": 5},
                {"skill": "mend", "tier": 3, "req": 6}
            ],
            "passives": [
                {"skill": "focus", "tier": 3, "req": 4},
                {"skill": "resilience", "tier": 1, "req": 5},
            ],
        },
        {
            "key": "spider_blade",
            "name": "蜘蛛鐮刀",
            "category": "sword",
            "actives": [
                {"skill": "poison_bite", "tier": 4, "req": 5},
            ],
            "passives": [
                {"skill": "grit", "tier": 2, "req": 4},
                {"skill": "focus", "tier": 2, "req": 4},
            ],
            "main_weapon": False,
        },
        {
            "key": "eye_of_the_spider",
            "name": "蜘蛛之眼",
            "category": "staff",
            "actives": [
                {"skill": "poison_throw", "tier": 4, "req": 5},
            ],
            "passives": [
                {"skill": "focus", "tier": 2, "req": 4},
                {"skill": "exoskeletal", "tier": 1, "req": 5},
            ],
            "main_weapon": False,
        },
        {
            "key": "spider_staff",
            "name": "蜘蛛法杖",
            "category": "staff",
            "actives": [
                {"skill": "poison_throw", "tier": 4, "req": 5},
                {"skill": "poison_bite", "tier": 4, "req": 5},
            ],
            "passives": [
                {"skill": "focus", "tier": 3, "req": 5},
                {"skill": "vitality", "tier": 1, "req": 5},
                {"skill": "consumption", "tier": 1, "req": 7}
            ],
        },
        {
            "key": "bone_bow",
            "name": "骸骨長弓",
            "category": "bow",
            "actives": [
                {"skill": "focus_shot", "tier": 3, "req": 2},
                {"skill": "barbed_arrow", "tier": 4, "req": 4},
            ],
            "passives": [
                {"skill": "fleetfoot", "tier": 3, "req": 2},
                {"skill": "focus", "tier": 3, "req": 4},
                {"skill": "haste", "tier": 2, "req": 6},
            ],
        },
    ],
    "mobs": [
        {
            "key": "slime",
            "name": "史萊姆",
            "tier": 1,
            "rounds_limit": 8,
            "hp": 30,
            "atk": 6,
            "def": 2,
            "speed": 6,
            "skills": [],
            "passives": [],
            "drops": [
                {"material": "slime_goo", "weight": 3, "min": 1, "max": 2},
                {"material": "sunherb", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "wild_boar",
            "name": "野豬",
            "tier": 1,
            "rounds_limit": 8,
            "hp": 60,
            "atk": 11,
            "def": 6,
            "speed": 8,
            "skills": [{"skill": "smash", "cooldown": 2, "hp_threshold": 1.0}],
            "passives": [],
            "drops": [
                {"material": "boar_hide", "weight": 3, "min": 1, "max": 2},
                {"material": "duskberry", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "wild_rabbit",
            "name": "野兔",
            "tier": 1,
            "rounds_limit": 8,
            "hp": 20,
            "atk": 4,
            "def": 1,
            "speed": 10,
            "skills": [],
            "passives": [
                {
                    "skill": "fleetfoot",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.7,
                }
            ],
            "drops": [
                {"material": "sunherb", "weight": 2, "min": 1, "max": 1},
                {"material": "rabbit_foot", "weight": 2, "min": 1, "max": 1},
            ],
        },
        {
            "key": "grey_wolf",
            "name": "灰狼",
            "tier": 2,
            "rounds_limit": 7,
            "hp": 80,
            "atk": 13,
            "def": 3,
            "speed": 12,
            "skills": [{"skill": "rending_howl", "cooldown": 3, "hp_threshold": 1.0}],
            "passives": [
                {
                    "skill": "enrage",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.4,
                }
            ],
            "drops": [
                {"material": "wolf_fang", "weight": 3, "min": 1, "max": 2},
                {"material": "wolf_hide", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "dire_wolf",
            "name": "兇狼",
            "tier": 2,
            "rounds_limit": 7,
            "hp": 120,
            "atk": 18,
            "def": 5,
            "speed": 14,
            "skills": [{"skill": "rending_howl", "cooldown": 3, "hp_threshold": 1.0}],
            "passives": [
                {
                    "skill": "enrage",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.7,
                },
                {
                    "skill": "haste",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.4,
                },
            ],
            "drops": [
                {"material": "wolf_fang", "weight": 3, "min": 1, "max": 2},
                {"material": "wolf_hide", "weight": 2, "min": 1, "max": 2},
            ],
        },
        {
            "key": "flame_lizard",
            "name": "火蜥蜴",
            "tier": 2,
            "rounds_limit": 7,
            "hp": 90,
            "atk": 14,
            "def": 4,
            "speed": 10,
            "skills": [{"skill": "spark", "cooldown": 0, "hp_threshold": 1.0}],
            "passives": [],
            "drops": [
                {"material": "lizard_tail", "weight": 3, "min": 1, "max": 1},
                {"material": "molt_skin", "weight": 2, "min": 1, "max": 2},
            ],
        },
        {
            "key": "giant_flame_lizard",
            "name": "巨型火蜥蜴",
            "tier": 2,
            "rounds_limit": 7,
            "hp": 150,
            "atk": 20,
            "def": 6,
            "speed": 8,
            "skills": [
                {"skill": "flame_throw", "cooldown": 1, "hp_threshold": 1.0},
                {"skill": "dazing_blow", "cooldown": 2, "hp_threshold": 0.5},
            ],
            "passives": [],
            "drops": [
                {"material": "lizard_tail", "weight": 3, "min": 1, "max": 3},
                {"material": "molt_skin", "weight": 3, "min": 1, "max": 3},
                {"material": "flame_lizard_core", "weight": 2, "min": 1, "max": 2},
            ],
        },
        {
            "key": "flower_slime",
            "name": "花朵史萊姆",
            "tier": 2,
            "rounds_limit": 7,
            "hp": 70,
            "atk": 12,
            "def": 3,
            "speed": 9,
            "skills": [{"skill": "mend", "cooldown": 1, "hp_threshold": 0.5}],
            "passives": [],
            "drops": [
                {"material": "slime_goo", "weight": 3, "min": 1, "max": 2},
                {"material": "duskberry", "weight": 2, "min": 1, "max": 2},
            ],
        },
        {
            "key": "stone_golem",
            "name": "石像巨人",
            "tier": 3,
            "rounds_limit": 6,
            "hp": 250,
            "atk": 15,
            "def": 15,
            "speed": 3,
            "skills": [{"skill": "quake", "cooldown": 3, "hp_threshold": 0.7}],
            "passives": [
                {
                    "skill": "thick_hide",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.8,
                },
                {
                    "skill": "flame_weakness",
                }
            ],
            "drops": [
                {"material": "golem_core", "weight": 1, "min": 1, "max": 1},
                {"material": "rough_stone", "weight": 3, "min": 2, "max": 4},
                {"material": "iron_ore", "weight": 2, "min": 1, "max": 2},
            ],
        },
        {
            "key": "dark_stone_golem",
            "name": "黑石巨人",
            "tier": 3,
            "rounds_limit": 6,
            "hp": 300,
            "atk": 20,
            "def": 20,
            "speed": 4,
            "skills": [
                {"skill": "quake", "cooldown": 3, "hp_threshold": 0.7},
                {"skill": "rock_throw", "cooldown": 2, "hp_threshold": 1.0},
            ],
            "passives": [
                {
                    "skill": "thick_hide",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.8,
                },
                {
                    "skill": "flame_weakness",
                }
            ],
            "drops": [
                {"material": "dark_golem_core", "weight": 5, "min": 1, "max": 1},
                {"material": "rough_stone", "weight": 6, "min": 2, "max": 4},
                {"material": "iron_ore", "weight": 4, "min": 1, "max": 2},
            ],
        },
        {
            "key": "rock_slime",
            "name": "碎石史萊姆",
            "tier": 2,
            "rounds_limit": 5,
            "hp": 80,
            "atk": 10,
            "def": 5,
            "speed": 8,
            "skills": [{"skill": "rock_throw", "cooldown": 2, "hp_threshold": 1.0}],
            "passives": [],
            "drops": [
                {"material": "iron_ore", "weight": 1, "min": 1, "max": 2},
                {"material": "slime_goo", "weight": 2, "min": 1, "max": 2},
            ],
        },
        {
            "key": "spider",
            "name": "蜘蛛",
            "tier": 2,
            "rounds_limit": 6,
            "hp": 60,
            "atk": 10,
            "def": 2,
            "speed": 8,
            "skills": [{"skill": "slash", "cooldown": 1, "hp_threshold": 1.0}],
            "passives": [],
            "drops": [
                {"material": "cobweb", "weight": 2, "min": 1, "max": 2},
                {"material": "thick_bark", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "cave_spider",
            "name": "洞穴蜘蛛",
            "tier": 2,
            "rounds_limit": 6,
            "hp": 70,
            "atk": 12,
            "def": 3,
            "speed": 10,
            "skills": [{"skill": "poison_fang", "cooldown": 1, "hp_threshold": 1.0}],
            "passives": [
                {
                    "skill": "exoskeletal",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.5,
                },
                {
                    "skill": "poison_mastery",
                }
            ],
            "drops": [
                {"material": "spider_fang", "weight": 1, "min": 1, "max": 2},
                {"material": "cobweb", "weight": 3, "min": 1, "max": 2},
            ],
        },
        {
            "key": "giant_spider",
            "name": "巨型蜘蛛",
            "tier": 3,
            "rounds_limit": 6,
            "hp": 150,
            "atk": 20,
            "def": 8,
            "speed": 10,
            "skills": [
                {"skill": "poison_fang", "cooldown": 1, "hp_threshold": 1.0},
                {"skill": "slash", "cooldown": 1, "hp_threshold": 0.5},
            ],
            "passives": [
                {
                    "skill": "exoskeletal",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.5,
                },
                {
                    "skill": "poison_mastery",
                }
            ],
            "drops": [
                {"material": "spider_fang", "weight": 2, "min": 1, "max": 2},
                {"material": "poison_gland", "weight": 1, "min": 1, "max": 1},
                {"material": "rabbit_foot", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "dire_spider",
            "name": "兇惡蜘蛛",
            "tier": 3,
            "rounds_limit": 6,
            "hp": 200,
            "atk": 25,
            "def": 10,
            "speed": 12,
            "skills": [
                {"skill": "poison_fang", "cooldown": 1, "hp_threshold": 1.0},
                {"skill": "slash", "cooldown": 1, "hp_threshold": 0.5},
            ],
            "passives": [
                {
                    "skill": "exoskeletal",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.5,
                },
                {
                    "skill": "poison_mastery",
                }
            ],
            "drops": [
                {"material": "spider_fang", "weight": 2, "min": 1, "max": 2},
                {"material": "wolf_hide", "weight": 1, "min": 1, "max": 1},
                {"material": "boar_hide", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "spiderling",
            "name": "小蜘蛛",
            "tier": 1,
            "rounds_limit": 6,
            "hp": 30,
            "atk": 5,
            "def": 1,
            "speed": 12,
            "skills": [],
            "passives": [],
            "drops": [
                {"material": "cobweb", "weight": 2, "min": 1, "max": 2},
                {"material": "moss_patch", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "mossy_ancient_golem",
            "name": "苔蘚古代魔像",
            "tier": 3,
            "rounds_limit": 6,
            "hp": 270,
            "atk": 15,
            "def": 15,
            "speed": 4,
            "skills": [
                {"skill": "quake", "cooldown": 3, "hp_threshold": 0.7},
                {"skill": "rock_throw", "cooldown": 2, "hp_threshold": 1.0},
                {"skill": "death_blow", "cooldown": 1, "hp_threshold": 0.5}
            ],
            "passives": [
                {
                    "skill": "thick_hide",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.8,
                }
            ],
            "drops": [
                {"material": "ancient_golem_core", "weight": 1, "min": 1, "max": 1},
                {"material": "thick_bark", "weight": 2, "min": 1, "max": 2},
                {"material": "moss_patch", "weight": 3, "min": 2, "max": 4},
            ],
        },
        {
            "key": "black_spider",
            "name": "黑蜘蛛",
            "tier": 4,
            # Balance note: T4/T5 speeds stay <= 12 -- fast mobs both act
            # more AND burn the doom clock faster (rounds = leader actions),
            # which is why the original 15-20 made the depths unwinnable.
            # Difficulty lives in atk/hp; bosses get longer rounds instead.
            "rounds_limit": 9,
            "hp": 200,
            "atk": 30,
            "def": 10,
            "speed": 10,
            "skills": [
                {"skill": "poison_bite", "cooldown": 1, "hp_threshold": 1.0},
                {"skill": "quick_strike", "cooldown": 0, "hp_threshold": 1.0},
                ],
            "passives": [
                {"skill": "poison_mastery"}
            ],
            "drops": [
                {"material": "spider_fang", "weight": 2, "min": 1, "max": 2},
                {"material": "spider_silk", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "red_spider",
            "name": "紅蜘蛛",
            "tier": 4,
            "rounds_limit": 9,
            "hp": 180,
            "atk": 35,
            "def": 8,
            "speed": 11,
            "skills": [
                {"skill": "poison_throw", "cooldown": 2, "hp_threshold": 1.0},
                {"skill": "poison_arrow", "cooldown": 1, "hp_threshold": 1.0}
                ],
            "passives": [
                {"skill": "poison_mastery"}
            ],
            "drops": [
                {"material": "spider_fang", "weight": 2, "min": 1, "max": 2},
                {"material": "spider_silk", "weight": 1, "min": 1, "max": 1},
                {"material": "spider_eye", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "grim_spider",
            "name": "恐懼蜘蛛",
            "tier": 4,
            "rounds_limit": 9,
            "hp": 250,
            "atk": 40,
            "def": 12,
            "speed": 12,
            "skills": [
                {"skill": "poison_bite", "cooldown": 1, "hp_threshold": 1.0},
                {"skill": "poison_throw", "cooldown": 0, "hp_threshold": 1.0},
                {"skill": "quick_strike", "cooldown": 1, "hp_threshold": 0.5}
            ],
            "passives": [
                {
                    "skill": "exoskeletal",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.5,
                },
                {"skill": "poison_mastery"}
            ],
            "drops": [
                {"material": "spider_scythe", "weight": 1, "min": 1, "max": 1},
                {"material": "poison_gland", "weight": 1, "min": 1, "max": 1},
                {"material": "cobweb", "weight": 3, "min": 1, "max": 3},
            ],
        },
        {
            "key": "guardian_spider",
            "name": "守護蜘蛛",
            "tier": 5,
            "rounds_limit": 9,
            "hp": 300,
            "atk": 45,
            "def": 15,
            "speed": 8,
            "skills": [
                {"skill": "poison_throw", "cooldown": 1, "hp_threshold": 1.0},
                # cd0 was an INFINITE wall: ~10% max HP re-shielded every
                # turn out-dps'd even a best-in-slot 4-man (0% win). cd3
                # makes it a burst window to punish, not a stalemate.
                {"skill": "perserverance", "cooldown": 3, "hp_threshold": 0.5},
            ],
            "passives": [
                {
                    "skill": "exoskeletal",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.9,
                },
                {"skill": "poison_mastery"},
                {
                    "skill": "flame_weakness",
                }
            ],
            "drops": [
                {"material": "cobweb", "weight": 3, "min": 1, "max": 3},
                {"material": "spider_egg", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "mixed_golem",
            "name": "混合魔像",
            "tier": 5,
            "rounds_limit": 9,
            "hp": 350,
            "atk": 50,
            "def": 20,
            "speed": 6,
            "skills": [
                {"skill": "quake", "cooldown": 3, "hp_threshold": 0.7},
                {"skill": "rock_throw", "cooldown": 2, "hp_threshold": 1.0},
                {"skill": "death_blow", "cooldown": 1, "hp_threshold": 0.5}
            ],
            "passives": [
                {
                    "skill": "thick_hide",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.8,
                },
                {
                    "skill": "flame_weakness",
                }
            ],
            "drops": [
                {"material": "ancient_golem_core", "weight": 1, "min": 1, "max": 1},
                {"material": "dark_golem_core", "weight": 1, "min": 1, "max": 1},
                {"material": "moss_patch", "weight": 2, "min": 1, "max": 2},
                {"material": "rough_stone", "weight": 3, "min": 2, "max": 4},
            ],  
        },
        {
            "key": "ice_golem",
            "name": "冰霜魔像",
            "tier": 5,
            "rounds_limit": 9,
            "hp": 400,
            "atk": 45,
            "def": 25,
            "speed": 5,
            "skills": [
                {"skill": "quake", "cooldown": 3, "hp_threshold": 0.7},
                {"skill": "ice_blast", "cooldown": 2, "hp_threshold": 1.0},
                {"skill": "death_blow", "cooldown": 1, "hp_threshold": 0.5}
            ],
            "passives": [
                {
                    "skill": "thick_hide",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.8,
                },
                {
                    "skill": "ice_mastery",
                }
            ],
            "drops": [
                {"material": "ice_golem_core", "weight": 1, "min": 1, "max": 1},
                {"material": "frost_essence", "weight": 2, "min": 1, "max": 2},
                {"material": "rough_stone", "weight": 3, "min": 2, "max": 4},
            ],  
        },
        {
            "key": "rock_golem",
            "name": "岩石魔像",
            "tier": 5,
            "rounds_limit": 9,
            "hp": 450,
            "atk": 50,
            "def": 30,
            "speed": 4,
            "skills": [
                {"skill": "quake", "cooldown": 3, "hp_threshold": 0.7},
                {"skill": "rock_throw", "cooldown": 2, "hp_threshold": 1.0},
                {"skill": "death_blow", "cooldown": 1, "hp_threshold": 0.5}
            ],
            "passives": [
                {
                    "skill": "thick_hide",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.8,
                },
                {
                    "skill": "flame_weakness",
                }   
                ],
            "drops": [
                {"material": "rock_golem_core", "weight": 1, "min": 1, "max": 1},
                {"material": "rough_stone", "weight": 3, "min": 2, "max": 4},
                {"material": "iron_ore", "weight": 2, "min": 1, "max": 2},
            ],
        },
        {
            "key": "enchanted_golem",
            "name": "附魔魔像",
            "tier": 5,
            "rounds_limit": 9,
            "hp": 400,
            "atk": 55,
            "def": 20,
            "speed": 6,
            "skills": [
                {"skill": "quake", "cooldown": 3, "hp_threshold": 0.7},
                {"skill": "rock_throw", "cooldown": 2, "hp_threshold": 1.0},
                {"skill": "death_blow", "cooldown": 1, "hp_threshold": 0.5}
            ],
            "passives": [
                {
                    "skill": "thick_hide",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.8,   
                },
                {
                    "skill": "magic_mastery",
                }
            ],
            "drops": [
                {"material": "enchanted_golem_core", "weight": 1, "min": 1, "max": 1},
                {"material": "magic_essence", "weight": 2, "min": 1, "max": 2},
                {"material": "rough_stone", "weight": 3, "min": 2, "max": 4},
            ],
        },
        {
            "key": "lava_golem",
            "name": "熔岩魔像",
            "tier": 5,
            "rounds_limit": 9,
            "hp": 500,
            "atk": 60,
            "def": 25,
            "speed": 5,
            "skills": [
                {"skill": "quake", "cooldown": 3, "hp_threshold": 0.7},
                {"skill": "lava_blast", "cooldown": 2, "hp_threshold": 1.0},
                {"skill": "death_blow", "cooldown": 1, "hp_threshold": 0.5}
            ],
            "passives": [
                {
                    "skill": "thick_hide",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.8,   
                },
                {
                    "skill": "magic_mastery",
                }
            ],
            "drops": [
                {"material": "lava_golem_core", "weight": 1, "min": 1, "max": 1},
                {"material": "fire_essence", "weight": 2, "min": 1, "max": 2},
                {"material": "rough_stone", "weight": 3, "min": 2, "max": 4},
            ],
        },
        # The weekly legion boss. Its hp only feeds percent effects; the pool it
        # is fought for comes from the ground's boss_hp.
        {
            "key": "ancient_golem",
            "name": "古代魔像",
            "tier": 5,
            "rounds_limit": 50,
            "hp": 600,
            "atk": 32,
            "def": 14,
            "speed": 4,
            "skills": [
                {"skill": "quake", "cooldown": 3, "hp_threshold": 0.7},
                {"skill": "rock_throw", "cooldown": 2, "hp_threshold": 1.0},
                {"skill": "death_blow", "cooldown": 1, "hp_threshold": 0.5}
            ],
            "passives": [
                {
                    "skill": "thick_hide",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.8,
                },
                {
                    "skill": "flame_weakness",  
                },
            ],
            "drops": [
                {"material": "ancient_golem_core", "weight": 1, "min": 1, "max": 1},
                {"material": "dark_golem_core", "weight": 1, "min": 1, "max": 1},
                {"material": "moss_patch", "weight": 2, "min": 1, "max": 2},
                {"material": "rough_stone", "weight": 3, "min": 2, "max": 4},
            ],
        },
        # The undead series: the graveyard (Lv6) is its base tier; the fortress
        # and the throne follow at later legion levels.
        {
            "key": "skeleton",
            "name": "骷髏",
            "tier": 3,
            "rounds_limit": 9,
            "hp": 102,
            "atk": 31,
            "def": 5,
            "speed": 8,
            "skills": [
                {"skill": "slash", "cooldown": 1, "hp_threshold": 1.0},
            ],
            "passives": [
                {"skill": "undead_body"},
                {"skill": "flame_weakness"},
            ],
            "drops": [
                {"material": "old_bone", "weight": 3, "min": 1, "max": 2},
                {"material": "iron_ore", "weight": 1, "min": 1, "max": 2},
            ],
        },
        {
            "key": "bone_hound",
            "name": "骷髏犬",
            "tier": 3,
            "rounds_limit": 9,
            "hp": 94,
            "atk": 31,
            "def": 3,
            "speed": 13,
            "skills": [
                {"skill": "rending_howl", "cooldown": 3, "hp_threshold": 1.0},
            ],
            "passives": [
                {"skill": "undead_body"},
                {"skill": "flame_weakness"},
                {
                    "skill": "haste",
                    "requirement_type": "hp_below",
                    "requirement_value": 0.5,
                },
            ],
            "drops": [
                {"material": "old_bone", "weight": 3, "min": 1, "max": 2},
                {"material": "wolf_fang", "weight": 1, "min": 1, "max": 2},
            ],
        },
        {
            "key": "rotting_corpse",
            "name": "腐屍",
            "tier": 3,
            "rounds_limit": 9,
            "hp": 246,
            "atk": 32,
            "def": 8,
            "speed": 4,
            "skills": [
                {"skill": "poison_fang", "cooldown": 3, "hp_threshold": 1.0},
                {"skill": "smash", "cooldown": 2, "hp_threshold": 1.0},
            ],
            "passives": [
                {"skill": "undead_body"},
                {"skill": "flame_weakness"},
            ],
            "drops": [
                {"material": "burial_cloth", "weight": 2, "min": 1, "max": 1},
                {"material": "old_bone", "weight": 2, "min": 1, "max": 2},
                {"material": "poison_gland", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "wraith",
            "name": "幽魂",
            "tier": 4,
            "rounds_limit": 9,
            "hp": 138,
            "atk": 35,
            "def": 4,
            "speed": 10,
            "skills": [
                {"skill": "grave_chill", "cooldown": 3, "hp_threshold": 1.0},
            ],
            "passives": [
                {"skill": "undead_body"},
                {"skill": "flame_weakness"},
            ],
            "drops": [
                {"material": "burial_cloth", "weight": 3, "min": 1, "max": 2},
                {"material": "night_flower", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "grave_keeper",
            "name": "守墓人",
            "tier": 4,
            "rounds_limit": 9,
            "hp": 377,
            "atk": 44,
            "def": 14,
            "speed": 6,
            "skills": [
                {"skill": "cleave", "cooldown": 3, "hp_threshold": 1.0},
                {"skill": "dazing_blow", "cooldown": 3, "hp_threshold": 1.0},
            ],
            "passives": [
                {"skill": "undead_body"},
                {"skill": "flame_weakness"},
            ],
            "drops": [
                {"material": "burial_cloth", "weight": 2, "min": 2, "max": 3},
                {"material": "old_bone", "weight": 2, "min": 3, "max": 5},
                {"material": "silver_ore", "weight": 1, "min": 2, "max": 4},
            ],
        },
    ],
    "grounds": [
        {
            "key": "verdant_meadow",
            "name": "翠綠草原",
            "danger": 1,
            "min_legion_level": 1,
            "description": "一望無際的草原，高聳的草叢中隱藏著未知的危險。",
            "pool": [
                {"mob": "slime", "weight": 3},
                {"mob": "wild_boar", "weight": 2},
                {"mob": "wild_rabbit", "weight": 3},
            ],
        },
        {
            "key": "whispering_forest",
            "name": "低語森林",
            "danger": 3,
            "min_legion_level": 2,
            "description": "樹木茂密的森林，彷彿傳來低語聲。",
            "pool": [
                {"mob": "wild_boar", "weight": 2},
                {"mob": "grey_wolf", "weight": 3},
                {"mob": "flame_lizard", "weight": 2},
                {"mob": "flower_slime", "weight": 2},
            ],
        },
        {
            "key": "mountain_pass",
            "name": "山脊小徑",
            "danger": 4,
            "min_legion_level": 3,
            "description": "崎嶇的山脊小徑，風聲呼嘯而過，隱藏著危險的生物。",
            "pool": [
                {"mob": "grey_wolf", "weight": 2},
                {"mob": "dire_wolf", "weight": 1},
                {"mob": "spider", "weight": 2},
                {"mob": "flame_lizard", "weight": 2},
                {"mob": "giant_flame_lizard", "weight": 1},
            ],
        },
        {
            "key": "sunken_quarry",
            "name": "沉沒採石場",
            "danger": 5,
            "min_legion_level": 4,
            "description": "這裡曾經是個繁榮的採石場，但現在已經荒廢了。",
            "pool": [
                {"mob": "rock_slime", "weight": 2},
                {"mob": "cave_spider", "weight": 1},
                {"mob": "stone_golem", "weight": 3},
                {"mob": "dark_stone_golem", "weight": 2},
            ],
        },
        {
            "key": "spider_nest",
            "name": "蜘蛛巢穴",
            "danger": 4,
            "min_legion_level": 4,
            "description": "這裡是蜘蛛的巢穴，空氣中充滿了黏稠的氣息。",
            "pool": [
                {"mob": "spider", "weight": 2},
                {"mob": "cave_spider", "weight": 1},
                {"mob": "dire_spider", "weight": 1},
                {"mob": "giant_spider", "weight": 1},
                {"mobs": ["spiderling", "spiderling"], "weight": 0.5},
                {"mobs": ["spiderling", "cave_spider"], "weight": 0.3},
                {"mobs": ["spiderling", "dire_spider"], "weight": 0.2},
                {"mobs": ["spiderling", "giant_spider"], "weight": 0.1},
            ],
        },
        {
            "key": "ancient_ruins",
            "name": "古代遺跡",
            "danger": 5,
            "min_legion_level": 5,
            "description": "這裡是古代文明的遺跡，充滿了神秘的氣息。",
            "pool": [
                {"mob": "dark_stone_golem", "weight": 2},
                {"mob": "black_spider", "weight": 3},
                {"mobs": ["black_spider", "spiderling"], "weight": 3},
                {"mobs": ["dark_stone_golem", "stone_golem"], "weight": 2},
                {"mobs": ["mossy_ancient_golem", "stone_golem", "stone_golem"], "weight": 1},
                {"mobs": ["mossy_ancient_golem", "dark_stone_golem"], "weight": 1},
            ],
        },
        {
            "key": "spider_nest_depths",
            "name": "蜘蛛巢穴深處",
            "danger": 5,
            "min_legion_level": 5,
            "description": "蜘蛛巢穴的深處，空氣中充滿了毒氣和黏稠的蛛絲。",
            "pool": [
                {"mob": "red_spider", "weight": 2},
                {"mob": "black_spider", "weight": 2},
                {"mob": "grim_spider", "weight": 1},
                {"mob": "guardian_spider", "weight": 1},
                {"mobs": ["grim_spider", "black_spider"], "weight": 1},
                {"mobs": ["grim_spider", "red_spider"], "weight": 1},
                {"mobs": ["guardian_spider", "black_spider"], "weight": 0.5},
                {"mobs": ["guardian_spider", "red_spider"], "weight": 0.5},
                {"mobs": ["guardian_spider", "red_spider", "black_spider"], "weight": 0.5},
            ],
        },
        {
            "key": "ancient_ruins_depths",
            "name": "古代遺跡深處",
            "danger": 5,
            "min_legion_level": 5,
            "description": "古代遺跡的深處，充滿了神秘的氣息。",
            "pool": [
                {"mob": "dark_stone_golem", "weight": 2},
                {"mob": "black_spider", "weight": 3},
                {"mobs": ["black_spider", "spiderling"], "weight": 3},
                {"mobs": ["dark_stone_golem", "stone_golem"], "weight": 2},
                {"mobs": ["mossy_ancient_golem", "stone_golem", "stone_golem"], "weight": 1},
                {"mobs": ["mossy_ancient_golem", "dark_stone_golem"], "weight": 1},
            ],
        },
        {
            "key": "desolate_graveyard",
            "name": "荒廢墓地",
            "danger": 5,
            "min_legion_level": 6,
            "description": "無人看守的墓地，入夜後總能聽見骨頭摩擦的聲音。",
            "pool": [
                {"mobs": ["skeleton", "skeleton"], "weight": 3},
                {"mobs": ["bone_hound", "bone_hound"], "weight": 2},
                {"mob": "rotting_corpse", "weight": 3},
                {"mobs": ["rotting_corpse", "skeleton"], "weight": 3},
                {"mobs": ["wraith", "skeleton"], "weight": 2},
                {"mobs": ["skeleton", "skeleton", "bone_hound"], "weight": 2},
                {"mob": "grave_keeper", "weight": 1},
                {"mobs": ["grave_keeper", "skeleton"], "weight": 1},
            ],
        },
        # boss_hp above 0 makes this a legion boss ground: hidden from the list
        # and from random runs, reached through the boss button. The pool holds
        # boss_hp per active member; one pool entry is rolled each week.
        {
            "key": "golem_altar",
            "name": "古代祭壇",
            "danger": 5,
            "min_legion_level": 5,
            "boss_hp": 12000,
            "description": "遺跡最深處的祭壇，沉睡的守護者每週都會甦醒一次。",
            "pool": [
                {"mob": "ancient_golem", "weight": 1},
            ],
        },
    ],
    # Gather sites. min_legion_level opens the site; a yield's "req" is the
    # player's own mine/garden mastery needed before it joins their roll table
    # (at least one yield needs no req). "empty_weight" = chance of nothing.
    "sites": [
        {
            "key": "old_mines_site",
            "name": "舊礦坑",
            "skill": "mine",
            "min_legion_level": 1,
            "description": "廢棄但是仍然有些許光線的礦坑。",
            "yields": [
                {"material": "iron_ore", "weight": 2, "min": 1, "max": 2},
                {"material": "rough_stone", "weight": 3, "min": 1, "max": 3},
                {"material": "rock_salt", "weight": 1, "min": 1, "max": 2, "req": 2},
            ],
        },
        {
            "key": "herb_garden_site",
            "name": "藥草園",
            "skill": "garden",
            "min_legion_level": 1,
            "description": "聞起來像雨水和泥土的氣息。",
            "yields": [
                {"material": "sunherb", "weight": 3, "min": 1, "max": 2},
                {"material": "duskberry", "weight": 2, "min": 1, "max": 2},
                {"material": "mint", "weight": 1, "min": 1, "max": 2, "req": 2},
            ],
        },
        {
            "key": "deep_shafts_site",
            "name": "深井礦道",
            "skill": "mine",
            "min_legion_level": 3,
            "description": "深不見底的礦道，曾經是個老舊的井口。",
            "yields": [
                {"material": "iron_ore", "weight": 3, "min": 2, "max": 3},
                {"material": "golem_core", "weight": 1, "min": 1, "max": 1},
                {"material": "sulfur", "weight": 1, "min": 1, "max": 2, "req": 3},
            ],
        },
        {
            "key": "ancient_ruins_site",
            "name": "古代遺跡",
            "skill": "garden",
            "min_legion_level": 3,
            "description": "古老的遺跡，似乎有些神秘的力量在其中。",
            "yields": [
                {"material": "thick_bark", "weight": 2, "min": 1, "max": 2},
                {"material": "raspberry", "weight": 2, "min": 1, "max": 2},
                {"material": "molt_skin", "weight": 1, "min": 1, "max": 1},
            ],
        },
        {
            "key": "abandoned_fortress_site",
            "name": "廢棄要塞",
            "skill": "mine",
            "min_legion_level": 5,
            "description": "曾經的要塞，如今只剩下斷垣殘壁。",
            "empty_weight": 5,  # risky site: "found nothing" next to the yields
            "yields": [
                {"material": "iron_ore", "weight": 2, "min": 1, "max": 3},
                {"material": "silver_ore", "weight": 2, "min": 2, "max": 4},
                {"material": "meteoric_iron", "weight": 1, "min": 1, "max": 1, "req": 6},
            ],
        },
        {
            "key": "enchanted_grove_site",
            "name": "魔法樹林",
            "skill": "garden",
            "min_legion_level": 5,
            "description": "樹林中充滿了魔法的氣息，似乎有些神秘的生物在其中棲息。",
            "yields": [
                {"material": "moss_patch", "weight": 3, "min": 1, "max": 3},
                {"material": "night_flower", "weight": 2, "min": 1, "max": 1},
                {"material": "bay_leaf", "weight": 1, "min": 1, "max": 1, "req": 6},
            ],  
        },
    ],
    # Recipes. Forge upgrades add "base_weapon": one unequipped copy of that
    # weapon is consumed and passes on part of its quality. Entry weapons have
    # none, so no line depends on which starter a player picked.
    "recipes": [
        {
            "key": "forge_iron_sword",
            "name": "鐵劍",
            "weapon": "iron_sword",
            "inputs": [
                {"material": "iron_ore", "qty": 5},
                {"material": "boar_hide", "qty": 2},
            ],
        },
        {
            "key": "forge_fang_dagger",
            "name": "狼牙短刀",
            "weapon": "fang_dagger",
            "inputs": [
                {"material": "wolf_fang", "qty": 3},
                {"material": "boar_hide", "qty": 1},
            ],
        },
        {
            "key": "forge_old_staff",
            "name": "老舊法杖",
            "weapon": "old_staff",
            "inputs": [
                {"material": "slime_goo", "qty": 3},
                {"material": "boar_hide", "qty": 3},
            ],
        },
        {
            "key": "forge_hunter_bow",
            "name": "獵弓",
            "weapon": "hunter_bow",
            "inputs": [
                {"material": "wolf_fang", "qty": 3},
                {"material": "wolf_hide", "qty": 1},
                {"material": "sunherb", "qty": 1},
            ],
        },
        {
            "key": "forge_golem_staff",
            "name": "魔像法杖",
            "weapon": "golem_staff",
            "base_weapon": "old_staff",
            "inputs": [
                {"material": "golem_core", "qty": 2},
                {"material": "iron_ore", "qty": 5},
            ],
        },
        {
            "key": "forge_stone_shield",
            "name": "石盾",
            "weapon": "stone_shield",
            "inputs": [
                {"material": "iron_ore", "qty": 5},
                {"material": "golem_core", "qty": 1},
            ],
        },
        {
            "key": "forge_blessed_gloves",
            "name": "祝福手套",
            "weapon": "blessed_gloves",
            "inputs": [
                {"material": "molt_skin", "qty": 5},
                {"material": "rabbit_foot", "qty": 2},
                {"material": "golem_core", "qty": 2},
            ],
        },
        {
            "key": "cook_hearty_stew",
            "name": "燉菜",
            "skill": "cook",
            "material": "hearty_stew",
            "qty": 2,
            "req": 0,
            "inputs": [
                {"material": "sunherb", "qty": 2},
                {"material": "duskberry", "qty": 1},
            ],
        },
        {
            "key": "cook_spring_roll",
            "name": "春捲",
            "skill": "cook",
            "material": "spring_roll",
            "qty": 2,
            "req": 1,
            "inputs": [
                {"material": "garden_salad", "qty": 1},
                {"material": "molt_skin", "qty": 1},
            ],
        },
        {
            "key": "brew_bitter_tonic",
            "name": "苦藥水",
            "skill": "brew",
            "material": "bitter_tonic",
            "qty": 1,
            "req": 1,
            "inputs": [
                {"material": "sunherb", "qty": 2},
                {"material": "duskberry", "qty": 2},
            ],
        },
        {
            "key": "brew_healing_potion",
            "name": "治癒藥水",
            "skill": "brew",
            "material": "healing_potion",
            "qty": 1,
            "req": 0,
            "inputs": [
                {"material": "duskberry", "qty": 1},
                {"material": "slime_goo", "qty": 2},
            ],
        },
        {
            "key": "forge_flame_lizard_staff",
            "name": "火蜥蜴法杖",
            "weapon": "flame_lizard_staff",
            "base_weapon": "old_staff",
            "inputs": [
                {"material": "flame_lizard_core", "qty": 2},
                {"material": "wolf_fang", "qty": 5},
                {"material": "rabbit_foot", "qty": 2},
            ],
        },
        {
            "key": "forge_dark_stone_sword",
            "name": "黑石巨劍",
            "weapon": "dark_stone_sword",
            "base_weapon": "iron_sword",
            "inputs": [
                {"material": "dark_golem_core", "qty": 2},
                {"material": "rough_stone", "qty": 5},
            ],
        },
        {
            "key": "forge_sleeve_arrow",
            "name": "袖箭",
            "weapon": "sleeve_arrow",
            "inputs": [
                {"material": "spider_fang", "qty": 2},
                {"material": "wolf_hide", "qty": 3},
                {"material": "iron_ore", "qty": 1},
            ],
        },
        {
            "key": "cook_rabbit_porridge",
            "name": "兔肉粥",
            "skill": "cook",
            "material": "rabbit_porridge",
            "qty": 1,
            "req": 2,
            "inputs": [
                {"material": "hearty_stew", "qty": 1},
                {"material": "rabbit_foot", "qty": 1},
            ],
        },
        {
            "key": "forge_flame_lizard_bow",
            "name": "火蜥弓",
            "weapon": "flame_lizard_bow",
            "base_weapon": "hunter_bow",
            "inputs": [
                {"material": "flame_lizard_core", "qty": 2},
                {"material": "spider_fang", "qty": 2},
                {"material": "thick_bark", "qty": 4},
                {"material": "cobweb", "qty": 2},
            ],
        },
        {
            "key": "brew_red_potion",
            "name": "紅色藥水",
            "skill": "brew",
            "material": "red_potion",
            "qty": 1,
            "req": 2,
            "inputs": [
                {"material": "healing_potion", "qty": 2},
                {"material": "raspberry", "qty": 2},
            ],
        },
        {
            "key": "brew_green_potion",
            "name": "綠色藥水",
            "skill": "brew",
            "material": "green_potion",
            "qty": 1,
            "req": 2,
            "inputs": [
                {"material": "cobweb", "qty": 3},
                {"material": "moss_patch", "qty": 2},
                {"material": "sunherb", "qty": 5},
            ],
        },
        {
            "key": "forge_forged_shield",
            "name": "鍛造盾牌",
            "weapon": "forged_shield",
            "base_weapon": "stone_shield",
            "inputs": [
                {"material": "golem_core", "qty": 1},
                {"material": "thick_bark", "qty": 3},
            ],
        },
        {
            "key": "forge_burning_blade",
            "name": "燃燒之刃",
            "weapon": "burning_blade",
            "base_weapon": "dark_stone_sword",
            "inputs": [
                {"material": "flame_lizard_core", "qty": 3},
            ],
        },
        {
            "key": "forge_spider_fang_blade",
            "name": "蜘蛛牙",
            "weapon": "spider_fang_blade",
            "base_weapon": "dark_stone_sword",
            "inputs": [
                {"material": "spider_fang", "qty": 4},
                {"material": "poison_gland", "qty": 2},
                {"material": "dark_golem_core", "qty": 1},
            ],
        },
        {
            "key": "forge_spider_web_bow",
            "name": "蛛網弓",
            "weapon": "spider_web_bow",
            "base_weapon": "hunter_bow",
            "inputs": [
                {"material": "spider_fang", "qty": 4},
                {"material": "cobweb", "qty": 5},
                {"material": "poison_gland", "qty": 3},
            ],
        },
        {
            "key": "forge_dark_golem_shield",
            "name": "黑石像盾",
            "weapon": "dark_golem_shield",
            "base_weapon": "stone_shield",
            "inputs": [
                {"material": "dark_golem_core", "qty": 3},
                {"material": "golem_core", "qty": 4},
                {"material": "rough_stone", "qty": 10},
            ],
        },
        {
            "key": "forge_ancient_golem_staff",
            "name": "古代魔像法杖",
            "weapon": "ancient_golem_staff",
            "base_weapon": "golem_staff",
            "inputs": [
                {"material": "ancient_golem_core", "qty": 3},
                {"material": "golem_core", "qty": 3},
                {"material": "silver_ore", "qty": 5},
                {"material": "cobweb", "qty": 15},
            ],
        },
        {
            "key": "forge_spider_blade",
            "name": "蜘蛛鐮刀",
            "weapon": "spider_blade",
            "base_weapon": "fang_dagger",
            "inputs": [
                {"material": "spider_scythe", "qty": 3},
                {"material": "spider_silk", "qty": 3},
                {"material": "spider_fang", "qty": 5},
                {"material": "silver_ore", "qty": 10},
            ],
        },
        {
            "key": "forge_eye_of_the_spider",
            "name": "蜘蛛之眼",
            "weapon": "eye_of_the_spider",
            "base_weapon": "blessed_gloves",
            "inputs": [
                {"material": "spider_eye", "qty": 4},
                {"material": "spider_silk", "qty": 5},
                {"material": "poison_gland", "qty": 4},
                {"material": "green_potion", "qty": 5},
            ],            
        },
        {
            "key": "forge_spider_staff",
            "name": "蜘蛛法杖",
            "weapon": "spider_staff",
            "base_weapon": "flame_lizard_staff",
            "inputs": [
                {"material": "spider_egg", "qty": 2},
                {"material": "spider_silk", "qty": 3},
                {"material": "poison_gland", "qty": 2},
                {"material": "silver_ore", "qty": 10},
            ],
        },
        {
            "key": "cook_tail_soup",
            "name": "尾骨湯",
            "skill": "cook",
            "material": "tail_soup",
            "qty": 1,
            "req": 2,
            "inputs": [
                {"material": "lizard_tail", "qty": 2},
                {"material": "molt_skin", "qty": 1},
                {"material": "cobweb", "qty": 3},
            ],
        },
        {
            "key": "cook_garden_salad",
            "name": "野菜沙拉",
            "skill": "cook",
            "material": "garden_salad",
            "qty": 1,
            "req": 0,
            "inputs": [
                {"material": "sunherb", "qty": 3},
            ],
        },
        {
            "key": "cook_roast_rabbit",
            "name": "烤兔腿",
            "skill": "cook",
            "material": "roast_rabbit",
            "qty": 1,
            "req": 3,
            "inputs": [
                {"material": "rabbit_foot", "qty": 1},
                {"material": "rock_salt", "qty": 2},
                {"material": "sunherb", "qty": 2},
            ],
        },
        {
            "key": "cook_raspberry_pie",
            "name": "樹莓派",
            "skill": "cook",
            "material": "raspberry_pie",
            "qty": 1,
            "req": 4,
            "inputs": [
                {"material": "raspberry", "qty": 3},
                {"material": "rock_salt", "qty": 1},
            ],
        },
        {
            "key": "cook_mint_spring_roll",
            "name": "薄荷春捲",
            "skill": "cook",
            "material": "mint_spring_roll",
            "qty": 1,
            "req": 5,
            "inputs": [
                {"material": "spring_roll", "qty": 2},
                {"material": "mint", "qty": 2},
                {"material": "night_flower", "qty": 1},
            ],
        },
        {
            "key": "cook_herb_risotto",
            "name": "香草燉飯",
            "skill": "cook",
            "material": "herb_risotto",
            "qty": 1,
            "req": 6,
            "inputs": [
                {"material": "roast_rabbit", "qty": 1},
                {"material": "tail_soup", "qty": 1},
                {"material": "bay_leaf", "qty": 1},
                {"material": "night_flower", "qty": 1},
            ],
        },
        {
            "key": "brew_mint_potion",
            "name": "薄荷藥水",
            "skill": "brew",
            "material": "mint_potion",
            "qty": 1,
            "req": 3,
            "inputs": [
                {"material": "bitter_tonic", "qty": 1},
                {"material": "mint", "qty": 2},
            ],
        },
        {
            "key": "brew_fireproof_potion",
            "name": "抗火藥水",
            "skill": "brew",
            "material": "fireproof_potion",
            "qty": 1,
            "req": 4,
            "inputs": [
                {"material": "sulfur", "qty": 2},
                {"material": "mint", "qty": 1},
            ],
        },
        {
            "key": "brew_antitoxin_potion",
            "name": "抗毒藥水",
            "skill": "brew",
            "material": "antitoxin_potion",
            "qty": 1,
            "req": 5,
            "inputs": [
                {"material": "green_potion", "qty": 2},
                {"material": "night_flower", "qty": 1},
            ],
        },
        {
            "key": "brew_special_tonic",
            "name": "特效藥",
            "skill": "brew",
            "material": "special_tonic",
            "qty": 1,
            "req": 6,
            "inputs": [
                {"material": "red_potion", "qty": 1},
                {"material": "mint_potion", "qty": 1},
                {"material": "meteoric_iron", "qty": 1},
                {"material": "night_flower", "qty": 1},
            ],
        },
        {
            "key": "forge_bone_bow",
            "name": "骸骨長弓",
            "weapon": "bone_bow",
            "base_weapon": "hunter_bow",
            "inputs": [
                {"material": "old_bone", "qty": 15},
                {"material": "burial_cloth", "qty": 5},
            ],
        },
    ],
    "upgrade_costs": [
        {"level": 2, "material": "slime_goo", "base_qty": 5},
        {"level": 2, "material": "boar_hide", "base_qty": 3},
        {"level": 3, "material": "wolf_fang", "base_qty": 5},
        {"level": 3, "material": "rough_stone", "base_qty": 10},
        {"level": 3, "material": "rabbit_foot", "base_qty": 3},
        {"level": 4, "material": "thick_bark", "base_qty": 5},
        {"level": 4, "material": "flame_lizard_core", "base_qty": 4},
        {"level": 4, "material": "golem_core", "base_qty": 6},
        {"level": 5, "material": "dark_golem_core", "base_qty": 5},
        {"level": 5, "material": "poison_gland", "base_qty": 6},
        {"level": 5, "material": "cobweb", "base_qty": 20},
        {"level": 6, "material": "silver_ore", "base_qty": 20},
        {"level": 6, "material": "spider_silk", "base_qty": 5},
        {"level": 6, "material": "dark_golem_core", "base_qty": 5},
    ],
    # Daily supply (once/day button on /legion). Grouped by contribution
    # threshold like upgrade_costs are by level: a player receives EVERY entry
    # at the HIGHEST threshold their contribution reaches -- not cumulative.
    "daily_reward": [
        {"threshold": 10, "material": "bitter_tonic", "qty": 1},
        {"threshold": 10, "material": "hearty_stew", "qty": 1},
        {"threshold": 50, "material": "bitter_tonic", "qty": 1},
        {"threshold": 50, "material": "hearty_stew", "qty": 2},
        {"threshold": 100, "material": "bitter_tonic", "qty": 2},
        {"threshold": 100, "material": "rabbit_porridge", "qty": 1},
    ],
}
