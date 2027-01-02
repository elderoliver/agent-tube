# AgentTube

An AI-powered video editing agent designed to automatically edit videos based on predefined rules, templates, and instructions configured by the user.

---

## 1. Project Overview

**AgentTube** uses AI agents to analyze raw video footage, suggest editing improvements, apply visual and audio effects, and generate a final edited video with minimal manual intervention. 

The editing process is divided into two main phases: **Pre-Editing** and **Editing**.

---

## 2. Core Workflow

AgentTube follows a structured, step-by-step workflow:

1. **Upload Raw Video**
   * The user uploads the original video footage to the platform.
2. **Pre-Editing Analysis**
   * AgentTube analyzes the video and suggests potential cuts, unnecessary segments to remove, transitions, and visual filters. *(This stage is called Pre-Editing).*
3. **Pre-Editing Approval**
   * The user reviews the AI-generated suggestions and approves or rejects the proposed changes.
4. **AI Enhancement Analysis**
   * After the pre-editing stage, AgentTube analyzes the video again and suggests additional media elements to make the content more engaging, such as:
     * Memes
     * Images
     * Video clips
     * Sound effects
     * Background music
     * Audio effects
   * AgentTube can automatically search for and download the selected media assets, organizing them into dedicated folders for the editing process.
5. **Editing Approval**
   * The user reviews the suggested media assets and editing instructions, then approves or rejects the proposed additions.
6. **Automatic Video Export**
   * Once all suggestions have been approved, AgentTube automatically applies the selected edits and exports the final video.

---

## 3. Editing Configuration

AgentTube allows users to configure how AI agents should analyze and edit their videos.

### 3.1. AI Agent Configuration
Users can create and configure AI agents by selecting an AI provider and model. 

**Supported providers include:**
* OpenAI
* DeepSeek

Each agent is responsible for analyzing video content, interpreting editing instructions, and suggesting actions based on the configured rules and templates.

### 3.2. Template Groups
A **Template Group** is a collection of related editing templates. Template groups allow users to organize editing configurations according to different video styles, projects, or purposes.

**Examples:**
* YouTube Videos
* Podcasts
* Marketing Videos
* Educational Content
* Social Media Videos

### 3.3. Templates
A **Template** defines a specific editing configuration or visual composition that an AI agent can use during the editing process. Templates describe how different visual and audio elements should be arranged and applied to a video, providing reusable editing instructions for consistent visual styles.

> **Example Composition:**
> * A background image covering the entire video.
> * A foreground image positioned in the center.
> * A descriptive text displayed over the composition.

### 3.4. Pre-Edit Templates
A **Pre-Edit Template** defines the rules and actions that an AI agent can apply during the pre-editing phase. These templates focus on improving the original footage before additional media elements are introduced.

**Examples:**
* Remove unnecessary segments
* Cut silent or irrelevant sections
* Apply video filters
* Adjust brightness and contrast


### 3.5. Edit Templates
An **Edit Template** defines the visual, audio, and creative elements that an AI agent can apply during the editing phase. These templates focus on enhancing the video with additional content and visual effects.

**Examples:**
* Add memes and images
* Insert external video clips
* Add background music
* Apply sound effects
* Display text overlays
* Create image compositions
* Apply transitions and animations
* Apply zoom effects
* Configure video transparency

---

## 4. Main Objective

The main objective of **AgentTube** is to automate the video editing process through configurable AI agents. 

Instead of manually editing every section of a video, users define their preferred editing rules, templates, and creative styles. AgentTube then analyzes the footage, proposes improvements, and executes the approved editing instructions automatically.

> **The goal is simple:** Upload a video, review the AI suggestions, approve the edits, and receive a finished video.