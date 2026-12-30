// Dune Permit: compare the visitor with the paper, and stamp it. What is stamped becomes true.

#include <VizEngine/Game.h>

#include <cmath>

using namespace VizEngine;

// Shows or hides a part of the scene, if there is one
static void ShowPart(Scene& scene, entt::entity part, bool show)
{
	if (scene.GetRegistry().valid(part))
		scene.SetEnabled(part, show);
}

// For the camera: the player stands behind the desk and looks around
struct Head : Behaviour
{
	float LookSpeed = 0.12f;  // Degrees for each pixel of the mouse
	float MostAside = 75.0f;  // Degrees to each side
	float MostUp = 35.0f;
	float MostDown = 45.0f;

	bool IsLooking() const { return m_IsLooking; }

	void OnStart() override
	{
		m_IsLooking = true;
		m_Middle = Get<Transform>().Rotation.y;
	}
	void OnDisable() override { Input::SetCursorCaptured(false); }

	void OnUpdate(float) override
	{
		const InputActions& actions = Engine::Get().GetActions();
		if (actions.IsPressed("LetGo")) m_IsLooking = false;
		Input::SetCursorCaptured(m_IsLooking);
		if (!m_IsLooking) return;

		const glm::vec2 look = glm::radians(LookSpeed) * actions.GetVector("Look");
		glm::vec3& rotation = Get<Transform>().Rotation;
		rotation.x = glm::clamp(rotation.x - look.y, -glm::radians(MostUp), glm::radians(MostDown));  // Down is positive
		rotation.y = glm::clamp(rotation.y - look.x, m_Middle - glm::radians(MostAside), m_Middle + glm::radians(MostAside));
	}

	// Later than everybody else: the click that takes the mouse back is not for them
	void OnLateUpdate(float) override
	{
		if (Engine::Get().GetActions().IsPressed("Use")) m_IsLooking = true;
	}

private:
	bool m_IsLooking = false;
	float m_Middle = 0.0f;
};

// The player has used a stamp
struct Stamped { bool IsApproved = false; };

// A stamp on the desk. It lights up while the player looks at it
struct Stamp : Behaviour
{
	bool Approves = false;
	float Reach = 6.5f;  // Degrees between the view and the stamp
	entt::entity Glow = entt::null;
	entt::entity Target = entt::null;  // Who wants to know it

	void OnStart() override { m_Height = Get<Transform>().Position.y; }
	void OnDisable() override { ShowPart(GetScene(), Glow, false); }

	void OnUpdate(float) override
	{
		const bool isSeen = IsSeen();
		ShowPart(GetScene(), Glow, isSeen);
		if (isSeen && Engine::Get().GetActions().IsPressed("Use"))
		{
			Stop(m_Story);
			m_Story = Run(Press());
			Messages::Send(GetScene(), Target, Stamped{ Approves }, GetEntity());
		}
	}

private:
	bool IsSeen() const
	{
		const entt::entity camera = GetScene().GetActiveCamera();
		const Head* head = Find<Head>(camera);
		if (!head || !head->IsLooking()) return false;
		const glm::mat4 view = GetScene().ComputeWorldMatrix(camera);
		const glm::vec3 way(GetScene().ComputeWorldMatrix(GetEntity())[3] - view[3]);
		return glm::dot(glm::normalize(way), glm::normalize(glm::vec3(view[2]))) > std::cos(glm::radians(Reach));
	}

	Task Press()
	{
		constexpr int steps = 18;
		for (int i = 1; i <= steps; i++)
		{
			const float part = static_cast<float>(i) / steps;
			Get<Transform>().Position.y = m_Height + 0.12f * std::sin(part * glm::two_pi<float>()) * (part < 0.5f ? 1.0f : 0.1f);
			co_await NextStep{};
		}
		Get<Transform>().Position.y = m_Height;
	}

	float m_Height = 0.0f;
	int m_Story = 0;
};

// Somebody with a paper
struct Visitor : Behaviour
{
	enum Claims { Nothing, Night, Day };

	std::vector<std::string> Lines;  // What stands in the paper
	int Claim = Nothing;             // What it says about the world
	float Speed = 1.6f;              // Meters per second

	Task WalkTo(glm::vec3 place)
	{
		constexpr float step = static_cast<float>(GameClock::StepTime);
		Transform& body = Get<Transform>();
		const float ground = body.Position.y;
		for (float time = 0.0f; ; time += step)
		{
			const glm::vec2 way(place.x - body.Position.x, place.z - body.Position.z);
			const float distance = glm::length(way);
			if (distance <= Speed * step) break;
			const glm::vec2 next = Speed * step * way / distance;
			body.Position += glm::vec3(next.x, 0.0f, next.y);
			body.Position.y = ground + 0.04f * std::abs(std::sin(7.0f * time));
			body.Rotation.y = std::atan2(-way.x, -way.y);  // The face is at -z
			co_await NextStep{};
		}
		body.Position = glm::vec3(place.x, ground, place.z);
		body.Rotation.y = 0.0f;
	}
};

// The rules of the game, from top to bottom
struct Day : Behaviour
{
	std::vector<entt::entity> Visitors;  // In the order in which they come
	entt::entity Sky = entt::null;       // Has the hour
	entt::entity Paper = entt::null;     // Lies on the desk while somebody waits
	entt::entity Lamps = entt::null;     // Shine at night
	std::vector<std::string> Credits;    // Who has made the models
	glm::vec3 Window{ 0.0f, 0.0f, 3.3f };
	glm::vec3 WayIn{ -9.0f, 0.0f, 7.5f };  // For those who are approved
	glm::vec3 WayBack{ 11.0f, 0.0f, 4.2f };
	float ChangeTime = 5.0f;  // Seconds between noon and midnight

	void OnStart() override
	{
		for (entt::entity visitor : Visitors)
			m_Queue.push_back(Find<Transform>(visitor) ? Find<Transform>(visitor)->Position : glm::vec3(0.0f));
		Run(Live());
	}

	void OnStamped(const Stamped& stamped, entt::entity)
	{
		if (m_IsWaiting) m_Answer = stamped.IsApproved;
	}

	void OnUpdate(float) override
	{
		ShowPart(GetScene(), Lamps, IsNight(0.8f));  // Already at sunset
		const std::vector<std::string>& text = Engine::Get().GetActions().IsHeld("Credits") ? Credits : m_Text;
		if (text.empty()) return;
		UIManager& ui = Engine::Get().GetUIManager();
		ui.StartOverlay("Paper");
		for (const std::string& line : text) ui.Text("%s", line.c_str());
		ui.EndWindow();
	}

private:
	Task Live()
	{
		while (true)
		{
			std::vector<std::string> report = { "REPORT OF THE DAY", "" };
			m_HasChanged = false;
			for (entt::entity entity : Visitors)
			{
				Visitor* visitor = Find<Visitor>(entity);
				if (!visitor) continue;
				co_await visitor->WalkTo(Window);

				ShowPart(GetScene(), Paper, true);
				m_Text = visitor->Lines;
				m_Text.insert(m_Text.end(), { "", "Is the paper right? Look at a stamp, and click." });
				m_Answer.reset();
				m_IsWaiting = true;
				co_await Until{ [this] { return m_Answer.has_value(); } };
				m_IsWaiting = false;
				m_Text.clear();
				co_await Seconds{ 0.6f };
				ShowPart(GetScene(), Paper, false);

				const bool isApproved = *m_Answer;
				report.push_back(Find<Name>(entity)->Value + (isApproved ? ": approved" : ": denied"));
				if (isApproved) co_await MakeTrue(visitor->Claim);
				co_await visitor->WalkTo(isApproved ? WayIn : WayBack);
			}

			report.insert(report.end(), { "", IsNight() ? "It is night at the checkpoint." : "The sun shines at the checkpoint.",
				m_HasChanged ? "It has always been like this." : "It was a day like every other.", "", "Enter: another day", "Hold C: credits" });
			m_Text = report;
			co_await Until{ [] { return Engine::Get().GetActions().IsPressed("NextDay"); } };
			m_Text.clear();
			for (size_t i = 0; i < Visitors.size(); i++)
				if (Transform* place = Find<Transform>(Visitors[i])) place->Position = m_Queue[i];
		}
	}

	// The world follows the paper
	Task MakeTrue(int claim)
	{
		Atmosphere* sky = Find<Atmosphere>(Sky);
		if (!sky || claim == Visitor::Nothing || (claim == Visitor::Night) == IsNight()) co_return;
		m_HasChanged = true;
		const float start = sky->Hour;
		const float hours = std::fmod((claim == Visitor::Night ? 24.0f : 12.0f) - start + 24.0f, 24.0f);
		const int steps = static_cast<int>(ChangeTime / GameClock::StepTime);
		for (int i = 1; i <= steps; i++)
		{
			sky->Hour = std::fmod(start + hours * glm::smoothstep(0.0f, 1.0f, static_cast<float>(i) / steps), 24.0f);
			co_await NextStep{};
		}
	}

	bool IsNight(float early = 0.0f) const
	{
		const Atmosphere* sky = Find<Atmosphere>(Sky);
		return sky && (sky->Hour < 6.0f + early || sky->Hour > 18.0f - early);
	}

	std::vector<glm::vec3> m_Queue;
	std::vector<std::string> m_Text;
	std::optional<bool> m_Answer;
	bool m_IsWaiting = false;
	bool m_HasChanged = false;  // The world is not the same as in the morning
};

VP_GAME(SceneRuntime&)
{
	ComponentRegistry::Register<Head>("Head")
		.Field("LookSpeed", &Head::LookSpeed, { 0.0f, 2.0f })
		.Field("MostAside", &Head::MostAside, { 0.0f, 180.0f })
		.Field("MostUp", &Head::MostUp, { 0.0f, 89.0f })
		.Field("MostDown", &Head::MostDown, { 0.0f, 89.0f });
	ComponentRegistry::Register<Stamp>("Stamp")
		.Field("Approves", &Stamp::Approves)
		.Field("Reach", &Stamp::Reach, { 1.0f, 45.0f })
		.Field("Glow", &Stamp::Glow)
		.Field("Target", &Stamp::Target);
	ComponentRegistry::Register<Visitor>("Visitor")
		.Field("Lines", &Visitor::Lines)
		.Choice("Claim", &Visitor::Claim, { "Nothing", "Night", "Day" })
		.Field("Speed", &Visitor::Speed, { 0.1f, 10.0f });
	ComponentRegistry::Register<Day>("Day")
		.Field("Visitors", &Day::Visitors)
		.Field("Sky", &Day::Sky)
		.Field("Paper", &Day::Paper)
		.Field("Lamps", &Day::Lamps)
		.Field("Credits", &Day::Credits)
		.Field("Window", &Day::Window)
		.Field("WayIn", &Day::WayIn)
		.Field("WayBack", &Day::WayBack)
		.Field("ChangeTime", &Day::ChangeTime, { 0.1f, 60.0f })
		.Receives<&Day::OnStamped>();
}
