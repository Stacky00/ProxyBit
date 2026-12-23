import os, random, sqlite3, asyncio
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands

TOKEN = os.getenv("DISCORD_TOKEN")
DB_PATH = os.getenv("DATABASE_PATH", "underworld.db")
START_BALANCE = 100_000
DAILY_AMOUNT = 25_000
ROB_COOLDOWN = 60 * 30
RAID_COOLDOWN = 60 * 60 * 6

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

db = sqlite3.connect(DB_PATH)
db.row_factory = sqlite3.Row
db.execute("""CREATE TABLE IF NOT EXISTS users (
 user_id INTEGER PRIMARY KEY, wallet INTEGER NOT NULL DEFAULT 0,
 bank INTEGER NOT NULL DEFAULT 0, daily_at TEXT, rob_at TEXT, raid_at TEXT
)""")
db.commit()

def user(uid):
    db.execute("INSERT OR IGNORE INTO users(user_id,wallet,bank) VALUES(?,?,?)",
               (uid, START_BALANCE, 0))
    db.commit()
    return db.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()

def change(uid, wallet=0, bank=0):
    user(uid)
    row = user(uid)
    if row["wallet"] + wallet < 0 or row["bank"] + bank < 0:
        raise ValueError("Solde insuffisant.")
    db.execute("UPDATE users SET wallet=wallet+?, bank=bank+? WHERE user_id=?",
               (wallet, bank, uid))
    db.commit()

def money(n):
    return f"{n:,.0f} $".replace(",", " ")

def embed(title, description, color=0xD4AF37):
    return discord.Embed(title=title, description=description, color=color)

async def reply(interaction, title, description, ephemeral=True):
    e = embed(title, description)
    if interaction.response.is_done():
        await interaction.followup.send(embed=e, ephemeral=ephemeral)
    else:
        await interaction.response.send_message(embed=e, ephemeral=ephemeral)

@bot.event
async def on_ready():
    try:
        synced = await bot.tree.sync()
        print(f"Connecté comme {bot.user}; {len(synced)} commandes synchronisées.")
    except Exception as exc:
        print("Erreur sync:", exc)

@bot.tree.command(name="balance", description="Voir ton portefeuille et ta banque")
async def balance(i: discord.Interaction):
    r=user(i.user.id)
    await reply(i, "💰 Ton argent", f"**Wallet :** {money(r['wallet'])}\n**Bank :** {money(r['bank'])}\n**Total :** {money(r['wallet']+r['bank'])}")

@bot.tree.command(name="daily", description="Réclamer ta récompense quotidienne")
async def daily(i: discord.Interaction):
    r=user(i.user.id)
    now=datetime.now(timezone.utc)
    if r["daily_at"]:
        last=datetime.fromisoformat(r["daily_at"])
        remaining=timedelta(hours=24)-(now-last)
        if remaining.total_seconds()>0:
            hours=int(remaining.total_seconds()//3600); mins=int((remaining.total_seconds()%3600)//60)
            return await reply(i,"⏳ Daily",f"Reviens dans **{hours} h {mins} min**.",True)
    change(i.user.id,wallet=DAILY_AMOUNT)
    db.execute("UPDATE users SET daily_at=? WHERE user_id=?",(now.isoformat(),i.user.id)); db.commit()
    await reply(i,"🎁 Récompense quotidienne",f"Tu reçois **{money(DAILY_AMOUNT)}** dans ton Wallet !")

@bot.tree.command(name="work", description="Travailler pour gagner de l'argent")
async def work(i: discord.Interaction):
    amount=random.randint(5_000,15_000)
    change(i.user.id,wallet=amount)
    await reply(i,"🧰 Travail terminé",f"Tu as gagné **{money(amount)}**.")

@bot.tree.command(name="deposit", description="Déposer de l'argent dans ta banque")
@app_commands.describe(amount="Montant à déposer")
async def deposit(i: discord.Interaction, amount: app_commands.Range[int,1,1_000_000_000]):
    try: change(i.user.id,wallet=-amount,bank=amount)
    except ValueError: return await reply(i,"❌ Solde insuffisant","Tu n'as pas assez dans ton Wallet.",True)
    await reply(i,"🏦 Dépôt effectué",f"Tu as déposé **{money(amount)}**.")

@bot.tree.command(name="withdraw", description="Retirer de l'argent de ta banque (attention aux voleurs)")
@app_commands.describe(amount="Montant à retirer")
async def withdraw(i: discord.Interaction, amount: app_commands.Range[int,1,1_000_000_000]):
    try: change(i.user.id,wallet=amount,bank=-amount)
    except ValueError: return await reply(i,"❌ Solde insuffisant","Tu n'as pas assez dans ta Bank.",True)
    await reply(i,"💸 Retrait effectué",f"Tu as retiré **{money(amount)}**. Ton Wallet est maintenant exposé aux ROB.")

@bot.tree.command(name="pay", description="Envoyer de l'argent à un membre")
async def pay(i: discord.Interaction, member: discord.Member, amount: app_commands.Range[int,1,1_000_000_000]):
    if member.bot or member.id==i.user.id: return await reply(i,"❌ Paiement impossible","Choisis un autre membre.",True)
    try: change(i.user.id,wallet=-amount); change(member.id,wallet=amount)
    except ValueError: return await reply(i,"❌ Solde insuffisant","Tu n'as pas assez dans ton Wallet.",True)
    await reply(i,"💸 Paiement envoyé",f"{i.user.mention} a envoyé **{money(amount)}** à {member.mention}.")

class CoinView(discord.ui.View):
    def __init__(self, uid, amount):
        super().__init__(timeout=45); self.uid=uid; self.amount=amount; self.done=False
    async def finish(self, interaction, choice):
        if interaction.user.id!=self.uid: return await interaction.response.send_message("Ce n'est pas ton jeu.",ephemeral=True)
        if self.done: return await interaction.response.send_message("Partie terminée.",ephemeral=True)
        self.done=True; result=random.choice(["Pile","Face"])
        if choice==result:
            change(self.uid,wallet=self.amount * 2)
            desc=f"Résultat : **{result}**. Tu gagnes **{money(self.amount)}** net !"
        else:
            desc=f"Résultat : **{result}**. Tu perds **{money(self.amount)}**."
        for c in self.children: c.disabled=True
        await interaction.response.edit_message(embed=embed("🪙 Pile ou face",desc),view=self)
    @discord.ui.button(label="Pile",style=discord.ButtonStyle.primary)
    async def pile(self,i,b): await self.finish(i,"Pile")
    @discord.ui.button(label="Face",style=discord.ButtonStyle.secondary)
    async def face(self,i,b): await self.finish(i,"Face")

@bot.tree.command(name="coinflip", description="Miser sur pile ou face")
async def coinflip(i: discord.Interaction, amount: app_commands.Range[int,1,1_000_000_000]):
    r=user(i.user.id)
    if r["wallet"]<amount: return await reply(i,"❌ Solde insuffisant","Retire de l'argent de ta Bank avec /withdraw.",True)
    change(i.user.id,wallet=-amount)
    await i.response.send_message(embed=embed("🪙 Pile ou face",f"Mise : **{money(amount)}**\nChoisis ton côté."),view=CoinView(i.user.id,amount),ephemeral=True)

@bot.tree.command(name="roulette", description="Jouer à la roulette : rouge, noir ou vert")
@app_commands.describe(bet="rouge, noir ou vert", amount="Montant de la mise")
async def roulette(i: discord.Interaction, bet: str, amount: app_commands.Range[int,1,1_000_000_000]):
    bet=bet.lower()
    if bet not in ("rouge","noir","vert"): return await reply(i,"Choix invalide","Choisis rouge, noir ou vert.",True)
    if user(i.user.id)["wallet"]<amount: return await reply(i,"Solde insuffisant","Retire de l'argent avec /withdraw.",True)
    result=random.choices(["rouge","noir","vert"],weights=[18,18,1])[0]
    if bet==result:
        winnings=amount*(14 if result=="vert" else 2)
        change(i.user.id,wallet=winnings-amount)
        desc=f"La bille tombe sur **{result.upper()}**. Tu gagnes **{money(winnings)}** au total."
    else:
        change(i.user.id,wallet=-amount)
        desc=f"La bille tombe sur **{result.upper()}**. Tu perds **{money(amount)}**."
    await reply(i,"🎡 Roulette",desc)

@bot.tree.command(name="blackjack", description="Blackjack simplifié contre le croupier")
async def blackjack(i: discord.Interaction, amount: app_commands.Range[int,1,1_000_000_000]):
    if user(i.user.id)["wallet"]<amount: return await reply(i,"Solde insuffisant","Retire de l'argent avec /withdraw.",True)
    def card(): return random.choice([2,3,4,5,6,7,8,9,10,10,10,11])
    p=[card(),card()]; d=[card(),card()]
    def total(hand):
        s=sum(hand); aces=hand.count(11)
        while s>21 and aces: s-=10; aces-=1
        return s
    change(i.user.id,wallet=-amount)
    # Partie courte automatique : le joueur reçoit une main et choisit implicitement de rester.
    while total(d)<17: d.append(card())
    pt,dt=total(p),total(d)
    if pt>21: result=f"Tu dépasses 21. Tu perds {money(amount)}."
    elif dt>21 or pt>dt: change(i.user.id,wallet=amount*2); result=f"Tu gagnes {money(amount)} net !"
    elif pt==dt: change(i.user.id,wallet=amount); result="Égalité : ta mise est rendue."
    else: result=f"Le croupier gagne. Tu perds {money(amount)}."
    await reply(i,"🃏 Blackjack",f"Tes cartes : **{p} = {pt}**\nCroupier : **{d} = {dt}**\n\n{result}")

@bot.tree.command(name="crash", description="Crash : encaisser à un multiplicateur choisi")
@app_commands.describe(amount="Mise", cashout="Multiplicateur de retrait entre 1.10 et 10.00")
async def crash(i: discord.Interaction, amount: app_commands.Range[int,1,1_000_000_000], cashout: app_commands.Range[float,1.1,10.0]):
    if user(i.user.id)["wallet"]<amount: return await reply(i,"Solde insuffisant","Retire de l'argent avec /withdraw.",True)
    change(i.user.id,wallet=-amount)
    crash_at=random.uniform(1.0,5.0)
    if cashout < crash_at:
        payout=int(amount*cashout); change(i.user.id,wallet=payout)
        desc=f"🚀 Le multiplicateur a atteint **{cashout:.2f}x** avant le crash à **{crash_at:.2f}x**.\nTu encaisses **{money(payout)}** (gain net : **{money(payout-amount)}**)."
    else:
        desc=f"💥 Crash à **{crash_at:.2f}x** avant ton retrait à {cashout:.2f}x. Tu perds **{money(amount)}**."
    await reply(i,"🚀 UNDERWORLD CRASH",desc)

@bot.tree.command(name="rob", description="Tenter de voler une partie du Wallet d'un joueur")
async def rob(i: discord.Interaction, target: discord.Member):
    if target.bot or target.id==i.user.id: return await reply(i,"Cible invalide","Choisis un autre membre.",True)
    r=user(i.user.id); t=user(target.id); now=datetime.now(timezone.utc)
    if r["rob_at"]:
        left=timedelta(seconds=ROB_COOLDOWN)-(now-datetime.fromisoformat(r["rob_at"]))
        if left.total_seconds()>0: return await reply(i,"⏳ ROB indisponible",f"Réessaie dans {int(left.total_seconds()//60)+1} minute(s).",True)
    db.execute("UPDATE users SET rob_at=? WHERE user_id=?",(now.isoformat(),i.user.id)); db.commit()
    if t["wallet"]<=0: return await reply(i,"🎯 ROB échoué",f"{target.mention} n'a pas d'argent dans son Wallet.")
    if random.random()<0.45:
        stolen=min(t["wallet"],max(1,int(t["wallet"]*random.uniform(.05,.20))))
        change(target.id,wallet=-stolen); change(i.user.id,wallet=stolen)
        desc=f"🚨 {i.user.mention} a volé **{money(stolen)}** à {target.mention} !"
    else:
        fine=min(r["wallet"],max(1000,int(r["wallet"]*.05)))
        if fine: change(i.user.id,wallet=-fine)
        desc=f"❌ {i.user.mention} a échoué son ROB contre {target.mention} et perd **{money(fine)}**."
    await reply(i,"🔪 ROB",desc)

class RaidView(discord.ui.View):
    def __init__(self, leader, target):
        super().__init__(timeout=120); self.leader=leader; self.target=target; self.members={leader}
    @discord.ui.button(label="Rejoindre le raid",style=discord.ButtonStyle.success)
    async def join(self,i,b):
        if self.target.id==i.user.id: return await i.response.send_message("Tu es la cible.",ephemeral=True)
        if len(self.members)>=6: return await i.response.send_message("Équipe complète (6 max).",ephemeral=True)
        self.members.add(i.user.id)
        await i.response.send_message(f"Tu as rejoint. Équipe : {len(self.members)}/4 minimum.",ephemeral=True)
    @discord.ui.button(label="Lancer le raid",style=discord.ButtonStyle.danger)
    async def launch(self,i,b):
        if i.user.id!=self.leader: return await i.response.send_message("Seul le chef du raid peut le lancer.",ephemeral=True)
        if len(self.members)<4: return await i.response.send_message("Il faut au moins 4 attaquants.",ephemeral=True)
        target=user(self.target.id); now=datetime.now(timezone.utc)
        if target["bank"]<=0: return await i.response.send_message("La banque de cette cible est vide.",ephemeral=True)
        # Défense automatique simplifiée; les chances augmentent avec l'équipe.
        success=random.random() < min(.65,.35+.05*(len(self.members)-4))
        if success:
            stolen=min(target["bank"],int(target["bank"]*random.uniform(.05,.20)))
            change(self.target.id,bank=-stolen)
            share=stolen//len(self.members)
            for uid in self.members: change(uid,wallet=share)
            desc=f"🏦 Raid réussi contre {self.target.mention} !\nButin : **{money(stolen)}**\nChaque attaquant reçoit **{money(share)}**."
        else:
            desc=f"🛡️ Raid repoussé ! {self.target.mention} conserve sa banque."
        for c in self.children: c.disabled=True
        await i.response.edit_message(embed=embed("🏦 Résultat du BANK RAID",desc),view=self)

@bot.tree.command(name="raid", description="Créer un raid bancaire (4 attaquants minimum)")
async def raid(i: discord.Interaction, target: discord.Member):
    if target.bot or target.id==i.user.id: return await reply(i,"Cible invalide","Choisis un autre membre.",True)
    r=user(i.user.id); now=datetime.now(timezone.utc)
    if r["raid_at"]:
        left=timedelta(seconds=RAID_COOLDOWN)-(now-datetime.fromisoformat(r["raid_at"]))
        if left.total_seconds()>0: return await reply(i,"⏳ Raid indisponible",f"Réessaie dans {int(left.total_seconds()//3600)+1} heure(s).",True)
    db.execute("UPDATE users SET raid_at=? WHERE user_id=?",(now.isoformat(),i.user.id)); db.commit()
    view=RaidView(i.user.id,target)
    await i.response.send_message(embed=embed("🏦 BANK RAID",f"Cible : {target.mention}\nIl faut **4 attaquants minimum** (6 maximum).\nLes joueurs peuvent rejoindre avec le bouton ci-dessous."),view=view)

@bot.tree.command(name="leaderboard", description="Voir le classement Cash, Bank ou Fortune totale")
@app_commands.describe(category="Choisis le classement à afficher")
@app_commands.choices(category=[
    app_commands.Choice(name="Cash (argent sur soi)", value="cash"),
    app_commands.Choice(name="Bank (argent en banque)", value="bank"),
    app_commands.Choice(name="Total (cash + banque)", value="total"),
])
async def leaderboard(i: discord.Interaction, category: app_commands.Choice[str]):
    column = {"cash": "wallet", "bank": "bank", "total": "(wallet + bank)"}[category.value]
    rows=db.execute(f"SELECT user_id,wallet,bank,(wallet+bank) total FROM users ORDER BY {column} DESC LIMIT 10").fetchall()
    lines=[]
    for n,r in enumerate(rows,1):
        member=i.guild.get_member(r["user_id"]) if i.guild else None
        name=member.display_name if member else f"Joueur {r['user_id']}"
        if category.value == "cash":
            detail=f"Cash : **{money(r['wallet'])}**"
        elif category.value == "bank":
            detail=f"En banque : **{money(r['bank'])}**"
        else:
            detail=f"Cash : {money(r['wallet'])}  |  Bank : {money(r['bank'])}  |  Total : **{money(r['total'])}**"
        lines.append(f"**{n}. {name}** — {detail}")
    title={"cash":"💵 Classement CASH", "bank":"🏦 Classement BANK", "total":"💎 Classement FORTUNE TOTALE"}[category.value]
    # Public uniquement quand un joueur demande explicitement le leaderboard.
    await i.response.send_message(embed=embed(title,"\n".join(lines) if lines else "Aucun joueur pour le moment."),ephemeral=False)

@bot.tree.command(name="give", description="ADMIN : donner de l'argent")
@app_commands.checks.has_permissions(administrator=True)
async def give(i: discord.Interaction, member: discord.Member, amount: app_commands.Range[int,1,1_000_000_000], account: str="wallet"):
    if account not in ("wallet","bank"): return await reply(i,"Compte invalide","Choisis wallet ou bank.",True)
    change(member.id,**{account:amount})
    await reply(i,"✅ Argent ajouté",f"{money(amount)} ajouté au {account} de {member.mention}.",True)

@give.autocomplete("account")
async def account_choices(i,current):
    return [app_commands.Choice(name=x,value=x) for x in ("wallet","bank") if current.lower() in x]

@bot.tree.error
async def on_app_command_error(i,error):
    msg="Tu n'as pas la permission nécessaire." if isinstance(error,app_commands.MissingPermissions) else "Une erreur est survenue. Réessaie."
    if i.response.is_done(): await i.followup.send(msg,ephemeral=True)
    else: await i.response.send_message(msg,ephemeral=True)

if not TOKEN:
    raise RuntimeError("La variable DISCORD_TOKEN est absente dans Railway.")
bot.run(TOKEN)
